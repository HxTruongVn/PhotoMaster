import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import numpy as np
from PIL import Image
from photomaster.caf.core import masks, extract, portrait
from photomaster.caf.photoshop import prepare
from photomaster.core.framing import render


class Caf(unittest.TestCase):
    def setUp(self):
        self.im = Image.fromarray(
            np.random.default_rng(1).integers(0, 255, (120, 200, 3), dtype=np.uint8)
        )

    def gap(self):
        m = Image.new("L", self.im.size)
        m.paste(255, (0, 0, 10, self.im.height))
        return self.im, m

    def test_missing_area_only(self):
        from photomaster.caf.core import complete

        base, m = self.gap()
        result, _ = complete(
            base,
            m,
            dict(caf=True, caf_options=dict(engine="telea", overlap=1, feather=0)),
            lambda: False,
        )
        np.testing.assert_array_equal(np.asarray(result)[:, 10:], np.asarray(base)[:, 10:])

    def test_overlap_percent_and_edges(self):
        for unit in (100, 200, 400):
            image = Image.new("L", (unit, unit * 2))
            image.paste(255, (0, 0, 11, unit * 2))
            plan = masks(image, 2, 1)
            self.assertEqual(plan.generation.getbbox(), (0, 0, 11 + unit // 50, unit * 2))
            self.assertEqual(plan.blend.getbbox(), (0, 0, 11 + unit // 100, unit * 2))
            self.assertTrue(0 < plan.blend.getpixel((11, 1)) < 255)
        with self.assertRaises(ValueError):
            masks(image, 1, 2)
        self.assertEqual(masks(image, 0).generation.tobytes(), image.tobytes())

    def test_strict_and_extract(self):
        base, m = self.gap()
        for engine in ["telea", "patch"]:
            plan = masks(m, 4)
            layer = extract(base, plan, engine)
            result = base.copy()
            result.paste(layer, mask=layer.getchannel("A"))
            mask = np.asarray(m) == 0
            np.testing.assert_array_equal(np.asarray(result)[mask], np.asarray(base)[mask])
            self.assertEqual(layer.getchannel("A").tobytes(), m.tobytes())
            self.assertFalse(np.asarray(layer)[mask].any())

    def test_skip_cancel_invalid(self):
        with patch("photomaster.caf.core.fill") as fill:
            layer = extract(self.im, masks(Image.new("L", self.im.size)), "lama")
            self.assertIsNone(layer)
            fill.assert_not_called()
        with self.assertRaises(ValueError):
            extract(self.im, masks(Image.new("L", self.im.size, 255)), "patch")
        base, m = self.gap()
        with self.assertRaises(InterruptedError):
            extract(base, masks(m), "telea", lambda: True)

    def test_rotate_portrait(self):
        lm = dict(face_count=1, lx=70, rx=130, ly=60, ry=60)
        p = dict(
            spec=dict(w=200, h=120),
            final_dist_pc=0.3,
            final_eye_y_pc=0.5,
            final_dx_norm=0,
            final_rot_deg=25,
            final_bright=0,
            final_contrast=0,
        )
        cropped = render(self.im, self.im.size, lm, p, (255, 255, 255))
        d = dict(caf=True, caf_options=dict(engine="telea", overlap=2, feather=0))
        result = portrait(self.im, self.im.size, lm, p, cropped, d, lambda: False)
        self.assertEqual(cropped.getpixel((100, 60)), result.getpixel((100, 60)))
        self.assertNotEqual(cropped.tobytes(), result.tobytes())
        d["chk_cut"] = True
        with self.assertRaises(ValueError):
            portrait(self.im, self.im.size, lm, p, cropped, d, lambda: False)

    def test_quick_and_export(self):
        from photomaster.caf.core import complete

        background = (20, 80, 200)
        img = Image.new("RGB", (100, 100), background)
        img.paste("red", (10, 50, 80, 100))
        m = Image.new("L", img.size)
        m.paste(255, (0, 0, 10, 100))
        alpha = Image.new("L", img.size)
        d = dict(
            caf=True,
            chk_cut=True,
            caf_options=dict(engine="lama", overlap=2, feather=1),
        )
        with patch(
            "photomaster.caf.core.fill",
            return_value=Image.new("RGB", img.size, "green"),
        ) as f:
            self.assertIs(complete(img, m, d, lambda: False, alpha)[0], img)
            alpha.paste(255, (10, 50, 80, 100))
            a, _ = complete(img, m, d, lambda: False, alpha, quick=True)
            self.assertEqual(a.getpixel((0, 60)), (128, 95, 117))
            self.assertEqual(img.getpixel((0, 60)), background)
            self.assertEqual(a.getpixel((0, 40)), background)
            complete(img, m, dict(d, chk_cut=False), lambda: False, quick=True)
            f.assert_not_called()
            b, layer = complete(img, m, d, lambda: False, alpha)
            f.assert_called_once()
            self.assertEqual(layer.getchannel("A").getbbox(), (0, 50, 11, 100))
            self.assertEqual(b.getpixel((0, 60)), (0, 128, 0))
            self.assertEqual(b.getpixel((0, 49)), background)
            self.assertEqual(b.getpixel((13, 60)), (255, 0, 0))

    def cfg(self):
        return dict(
            expectedId=4,
            state=7,
            srgb=True,
            sourceW=200,
            sourceH=120,
            spec=dict(w=200, h=120),
            leftEyeX=0.35,
            rightEyeX=0.65,
            leftEyeY=0.5,
            rightEyeY=0.5,
            rotation=0,
            shift=0.05,
            eyeDist_pc=0.3,
            eyeY_pc=0.5,
        )

    def test_native_no_extra_render(self):
        ps = Mock()
        with tempfile.TemporaryDirectory() as t:
            cfg = self.cfg()
            prepare(
                ps,
                cfg,
                dict(caf_options=dict(engine="photoshop", overlap=2, feather=0)),
                t,
                lambda: False,
            )
            self.assertEqual(Path(cfg["cafBlend"]).read_bytes().count(255), 1200)
            self.assertEqual(Path(cfg["cafSelection"]).read_bytes().count(255), 1440)
            cfg = dict(self.cfg(), shift=0)
            prepare(ps, cfg, {}, t, lambda: False)
            self.assertNotIn("cafBlend", cfg)
            ps.run_pipeline.assert_not_called()

    def test_local_one_proof(self):
        ps = Mock()
        ps.run_pipeline.side_effect = lambda job, items, cfg, timeout: self.im.save(
            cfg["previewPath"]
        )
        with tempfile.TemporaryDirectory() as t:
            cfg = self.cfg()
            prepare(
                ps,
                cfg,
                dict(caf_options=dict(engine="telea", overlap=1, feather=0)),
                t,
                lambda: False,
            )
            self.assertEqual(ps.run_pipeline.call_count, 1)
            self.assertTrue(Path(cfg["cafPatch"]).exists())

    def test_photoshop_cutout_respects_background(self):
        ps = Mock()
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "mask.raw"
            cfg = dict(self.cfg(), maskPath=str(path))
            a = Image.new("L", self.im.size)
            path.write_bytes(a.tobytes())
            prepare(ps, cfg, {}, t, lambda: False)
            self.assertNotIn("cafBlend", cfg)
            a.paste(255, (0, 60, 200, 120))
            path.write_bytes(a.tobytes())
            prepare(ps, cfg, {}, t, lambda: False)
            matte = Image.frombytes("L", self.im.size, Path(cfg["cafBlend"]).read_bytes())
            self.assertEqual(matte.getbbox(), (0, 60, 10, 120))
            ps.run_pipeline.assert_not_called()

    def test_only_matching_proof_reuses_patch(self):
        ps = Mock()
        data = dict(caf_options=dict(engine="photoshop", overlap=2, feather=1))
        with tempfile.TemporaryDirectory() as t:
            cfg = self.cfg()
            cfg["maskPath"] = str(Path(t) / "selection.raw")
            Path(cfg["maskPath"]).write_bytes(bytes([255]) * 24000)
            key, file = prepare(ps, cfg, dict(data, preview=True), t, lambda: False)
            self.assertEqual(cfg["cafCachePath"], str(file))
            saved = key, self.im.tobytes()
        for change in ({}, {"shift": 0.07}, {"state": 8}, {"expectedId": 33},
                       {"bright": 1}, {"different_mask": True}, {"batch": True},
                       {"feather": 0}, {"overlap": 3}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as t:
                cfg = self.cfg()
                cfg["maskPath"] = str(Path(t) / "selection.raw")
                Path(cfg["maskPath"]).write_bytes(bytes([250 if "different_mask" in change else 255]) * 24000)
                for name in ("shift", "state", "expectedId", "bright"):
                    if name in change:
                        cfg[name] = change[name]
                options = dict(data["caf_options"])
                for name in ("overlap", "feather"):
                    if name in change:
                        options[name] = change[name]
                prepare(ps, cfg, dict(caf_options=options, batch=change.get("batch")), t,
                        lambda: False, saved)
                if change:
                    self.assertIn("cafSelection", cfg)
                else:
                    self.assertNotIn("cafSelection", cfg)
                    self.assertEqual(Path(cfg["cafPatch"]).read_bytes(), saved[1])
        ps.run_pipeline.assert_not_called()

    def test_lama_shape(self):
        from photomaster.caf import lama

        base, m = self.gap()
        session = Mock()
        session.run.return_value = [np.full((1, 3, 512, 512), 125, np.float32)]
        with patch.object(lama, "session", return_value=session):
            out = extract(base, masks(m), "lama")
            inp = session.run.call_args.args[1]
            self.assertEqual(inp["image"].shape, (1, 3, 512, 512))
            self.assertEqual(inp["mask"].shape, (1, 1, 512, 512))
            self.assertEqual(out.getpixel((5, 0)), (125, 125, 125, 255))
