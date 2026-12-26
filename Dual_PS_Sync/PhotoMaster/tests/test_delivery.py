import unittest
from unittest.mock import patch, Mock
import tempfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from photomaster.core import matting, external_apps
from photomaster.core.delivery import additional, encode_limited
from photomaster.core.presets import output_spec
from photomaster.core.framing import crop_parameters
from photomaster.core.face_analysis import visible_top
from photomaster.core.segmentation import repair_holes


def options(**kw):
    return dict(
        dict(
            choice="VN Passport (4x6)",
            target_dpi=300,
            paper="A4",
            gap_mm=2,
            margin_mm=3,
            marks=True,
            sld_dist=25,
            sld_y=60,
        ),
        **kw,
    )


def running():
    return False


class Delivery(unittest.TestCase):
    def test_physical(self):
        for dpi, mode, expected in [
            (300, False, (1200, 1800)),
            (300, True, (472, 709)),
            (600, True, (945, 1417)),
        ]:
            spec = output_spec(options(target_dpi=dpi, physical=mode))
            self.assertEqual((spec["w"], spec["h"]), expected)

    def test_external_apps(self):

        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "Ảnh & in"
            root.mkdir()
            photos = [root / f"{i}.jpg" for i in (3, 1)]
            for f in photos:
                f.touch()
            for ext in (".py", ".pyw", ".exe"):
                f = root / ("Crop print" + ext)
                f.touch()
                cmd = external_apps.command(str(f))
                self.assertEqual(cmd[-1], str(f))
                self.assertEqual(len(cmd), 1 if ext == ".exe" else 2)
            with self.assertRaises(ValueError):
                external_apps.command(str(photos[1]))

    def test_names(self):
        from datetime import datetime
        from photomaster.core.image_io import output_path

        with tempfile.TemporaryDirectory() as root:

            def ticket(local=False):
                return output_path(root, standalone=local, now=datetime(2026, 12, 26, 9, 5, 8))

            with ticket() as ps, ticket(True) as py, ticket() as duplicate:
                self.assertEqual(ps, Path(root).resolve() / "2026" / "thang 12" / "26-9h5m8.jpg")
                self.assertEqual(py.name, "26-9h5m8T.jpg")
                self.assertEqual(duplicate.name, "26-9h5m8_1.jpg")
                ps.write_bytes(b"keep")
                duplicate.with_suffix(".psd").touch()
            with ticket() as third:
                self.assertEqual(third.name, "26-9h5m8_2.jpg")
            self.assertEqual(ps.read_bytes(), b"keep")
            self.assertFalse(list(ps.parent.glob("*.pm-lock")))

    def test_files(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "Ảnh.jpg"
            src = Image.new("RGB", (320, 480), "green")
            src.save(path)
            original = path.read_bytes()
            additional(options(kb=12, floor=75, copies=2, target_dpi=100), path, running)
            self.assertEqual(path.read_bytes(), original)
            self.assertLessEqual((path.parent / "Digital" / path.name).stat().st_size, 12 * 1024)
            self.assertFalse((path.parent / "Print").exists())
            with self.assertRaises(InterruptedError):
                encode_limited(src, 10, 75, 300, lambda: True)
            with self.assertRaises(ValueError):
                encode_limited(src, 1, 98, 300, running)

    def test_hair(self):
        m = np.zeros((200, 160), np.float32)
        m[26:170, 30:130] = 1
        m[1, 80] = 1
        top = visible_top(m, 80, 90, 50, 150)
        self.assertEqual(top, 26)
        lm = dict(lx=55, rx=105, ly=90, ry=90, chin_y=150, hair_top=top)
        p = crop_parameters(options(hair_fit=True), lm)
        self.assertAlmostEqual(p["final_eye_y_pc"] - 64 / (50 / (0.25 * 2 / 3)), 0.1)

    def test_selective_repair(self):
        m = np.full((200, 160), 255, np.uint8)
        m[100:104, 80:83] = 0
        m[5:9, 80:83] = 0
        m[110:132, 58:78] = 0
        result = repair_holes(
            Image.fromarray(m), dict(lx=55, rx=105, ly=90, ry=90, chin_y=150), (160, 200)
        )
        self.assertEqual([result.getpixel(pt) for pt in [(81, 101), (81, 6), (65, 116)]], [255, 0, 0])

    def test_model_io(self):
        model = Mock()
        model.get_inputs.return_value = [SimpleNamespace(shape=[1, 3, None, None], name="image")]
        model.run.return_value = [np.ones((1, 1, 128, 128), np.float32)]
        with (
            patch.object(matting, "location", return_value=Path(__file__)),
            patch.object(matting, "session", return_value=model),
        ):
            result = matting.predict(np.zeros((121, 77, 3), np.uint8))
            t = model.run.call_args.args[1]["image"]
            self.assertEqual((t.shape[0], t.shape[1], t.shape[2] % 32, t.shape[3] % 32), (1, 3, 0, 0))
            self.assertEqual(result.shape, (121, 77))
            self.assertTrue((t == -1).all())
            with self.assertRaises(ValueError):
                matting.verify(Path(__file__))


class PortraitQuality(unittest.TestCase):
    def test_supported_torso_only(self):
        from photomaster.core.segmentation import support_shirt

        a = np.zeros((200, 120), np.float32)
        a[15:160, 35:85] = 1
        a[140:, :] = 1
        b = a.copy()
        a[-17:, -8:] = 0
        b[:10, :] = 1
        result = support_shirt(a, b)
        self.assertEqual(result[-1, -1], 1)
        self.assertTrue(np.array_equal(result[:110], a[:110]))
        self.assertTrue(np.array_equal(support_shirt(a, np.ones_like(b)), a))

    def test_top_rejects_connected_line(self):
        m = np.zeros((200, 160), np.float32)
        m[36:170, 30:130] = 1
        m[8:36, 76:83] = 1
        self.assertGreaterEqual(visible_top(m, 80, 90, 50, 150), 32)

    def test_spill_protects_solid_pixels(self):
        from photomaster.core.segmentation import clean_spill

        image = np.full((160, 140, 3), [30, 70, 180], np.uint8)
        mask = np.zeros((160, 140), np.uint8)
        mask[40:, 35:105] = 255
        mask[40:, 35] = 128
        image[40:, 35:105] = [45, 60, 100]
        fixed = clean_spill(image, mask, running)
        self.assertLess(fixed[50, 35, 2], image[50, 35, 2])
        self.assertTrue(np.array_equal(fixed[mask == 255], image[mask == 255]))
