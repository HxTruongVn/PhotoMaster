"""Run from the package root with python -m unittest discover -s tests."""

import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
import numpy as np
from photomaster.core.framing import background_color
from photomaster.core.image_io import batch_files, save_jpeg
from photomaster.core.session import EditSession
from photomaster.core.validation import validate_output
from photomaster.standalone.renderer import StandaloneRenderer


def settings(**changes):
    return dict(
        dict(
            choice="2.54x2.54",
            target_dpi=200,
            sld_y=50,
            sld_dist=30,
            move_x=0,
            auto_level=False,
            rot_tune=0,
            cut_engine=0,
            chk_cut=True,
            bg_mode="Trắng",
        ),
        **changes,
    )


class Processing(unittest.TestCase):
    def test_shapes(self):
        for ps in (False, True):
            a = validate_output(settings(), photoshop=ps)
            self.assertEqual((a["w"], a["h"]), (200, 200))
            self.assertEqual(
                validate_output(settings(choice="13x18"), photoshop=ps)["w"], 1500
            )
            for bad in (
                settings(choice="abc"),
                settings(choice="500x500"),
                settings(target_dpi=0),
            ):
                with self.assertRaises(ValueError):
                    validate_output(bad, photoshop=ps)

    def test_swatch(self):
        self.assertEqual(background_color(settings(bg_mode="Xanh")), (39, 114, 208))
        self.assertEqual(
            background_color(settings(bg_mode="Tùy chỉnh", hex_input="#203040")),
            (32, 48, 64),
        )
        with self.assertRaises(ValueError):
            background_color(settings(bg_mode="Tùy chỉnh", hex_input="zz"))

    def test_session_isolation(self):
        a, b = EditSession(), EditSession()
        a.paths.append("file")
        a.mask_edit = ((7, 3), "mask")
        self.assertEqual(a.edited_mask((7, 3)), "mask")
        self.assertIsNone(a.edited_mask((7, 4)))
        self.assertFalse(b.paths)
        self.assertIsNone(b.edited_mask((7, 3)))

    @patch(
        "photomaster.standalone.renderer.extract_preview_landmarks",
        return_value=dict(face_count=1, lx=70, ly=100, rx=130, ry=100),
    )
    @patch(
        "photomaster.standalone.renderer.segmentation.estimate",
        return_value=Image.new("L", (200, 200), 255),
    )
    def test_mask_follows_source_even_after_rotation_and_brightness(
        self, segment, landmarks
    ):
        with TemporaryDirectory() as tmp:
            s = EditSession()
            renderer = StandaloneRenderer(s)
            source = Path(tmp) / "Ảnh nguồn.jpg"
            Image.new("RGB", (200, 200), "red").save(source)

            def render(file, **options):
                data = settings(**options)
                return renderer.process(
                    file, data, background_color(data), lambda: False
                )

            render(source)
            a = np.full((200, 200), 255, np.uint8)
            a[90:110, 90:110] = 0
            s.mask_edit = (renderer.cache[0][0], a)
            image, mask = render(
                source, move_x=10, rot_tune=13, bright_tune=20, bg_mode="Xanh"
            )
            self.assertEqual(mask.getpixel((120, 100)), 0)
            self.assertEqual(mask.getpixel((100, 100)), 255)
            self.assertEqual(image.getpixel((120, 100)), (39, 114, 208))
            self.assertEqual(segment.call_count, 1)
            other = Path(tmp) / "next.jpg"
            image.save(other)
            self.assertEqual(render(other)[1].getpixel((100, 100)), 255)

    def test_exports_and_cancellation(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "a_PM_original.jpg"
            image = Image.new("RGB", (40, 60))
            image.save(src)
            with self.assertRaises(InterruptedError):
                save_jpeg(image, tmp, src, 300, lambda: True)
            self.assertFalse(list(Path(tmp).glob("*.part")))
            out = save_jpeg(image, tmp, src, 300, lambda: False)
            with Image.open(out) as im:
                self.assertEqual(im.size, (40, 60))
                self.assertEqual(im.info["dpi"], (300, 300))
            for ps in (True, False):
                self.assertEqual(batch_files(tmp, photoshop=ps), [src])
