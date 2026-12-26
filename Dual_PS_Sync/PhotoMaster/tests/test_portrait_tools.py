from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from PIL import Image, ImageDraw
import numpy as np
from photomaster.core.body_regions import Regions
from photomaster.core.portrait_tools import build, Recipe, load_garment
from photomaster.core.batch_regions import BatchRegions
from photomaster.ui.automatic_tools import preset


class PortraitTools(TestCase):
    def setUp(self):
        y, x = np.indices((160, 160))
        self.src = Image.fromarray(np.stack([x, y, x], -1).astype("uint8"))
        self.lm = dict(lx=61, ly=40, rx=99, ry=40, chin_y=73)
        masks = {
            k: (v * 255).astype("uint8")
            for k, v in dict(
                neck=(abs(x - 80) < 14) & (y >= 70) & (y < 90),
                protect=(abs(x - 80) < 26) & (y < 92),
                hair=(y < 22),
                face=(abs(x - 80) < 20) & (y >= 22) & (y < 70),
                clothes=(y > 79),
            ).items()
        }
        self.r = Regions(masks, [], ((25, 94, 0.99), (135, 106, 0.99)), 0.94)
        self.shirt = Image.new("RGBA", (200, 120))
        ImageDraw.Draw(self.shirt).rectangle((1, 1, 198, 119), fill="red")

    def test_alignment_and_mask(self):
        stack = build(self.src, (1,), self.r, self.lm, Recipe(balance=100))
        result = np.asarray(stack.compose(self.src))
        # Both original shoulder landmarks should meet on row 100.
        self.assertEqual((result[100, 25, 1], result[100, 135, 1]), (94, 106))
        self.assertTrue(
            np.array_equal(result[:, :, 1], np.array(stack.warp_mask(self.src.getchannel("G"))))
        )
        self.assertTrue(
            np.array_equal(
                result[self.r.masks["protect"] > 0], np.asarray(self.src)[self.r.masks["protect"] > 0]
            )
        )

    def test_shared_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "Áo.png"
            self.shirt.save(path)
            recipe = Recipe(balance=80, width=3, light=12, hair=-5, shirt=-10, garment=str(path))
            preset(Path(d) / "test.json", recipe)
            self.assertEqual(recipe, preset(Path(d) / "test.json"))
            batch = BatchRegions(
                dict(
                    save_dir=d,
                    save_regions=False,
                    auto_level=False,
                    manual_rot_override=False,
                    recipe=recipe,
                )
            )
            batch.start(1, "image.png")
            with patch("photomaster.core.body_regions.analyze", return_value=self.r) as analyze:
                stack = batch.process(self.src, np.asarray(self.src), self.lm, {})
                analyze.assert_called_once()
            self.assertEqual(len(stack.layers), 5)
            self.assertTrue(stack.compose(self.src).getpixel((80, 114))[0] > 180)
            self.assertEqual(self.src.getpixel((80, 114)), (80, 114, 80))

    def test_guard_and_missing_pose(self):
        self.r.shoulders = ()
        self.r.warnings = ["Thiếu mốc vai"]
        with self.assertRaises(ValueError):
            build(self.src, (), self.r, self.lm, Recipe(balance=20))
        guard = Image.new("L", self.src.size)
        guard.putpixel((80, 40), 255)
        stack = build(self.src, (), self.r, self.lm, Recipe(light=20), manual_guard=guard)
        out = stack.compose(self.src)
        self.assertEqual(out.getpixel((80, 40)), self.src.getpixel((80, 40)))
        self.assertNotEqual(out.getpixel((81, 40)), self.src.getpixel((81, 40)))

    def test_invalid_template_and_parameters(self):
        with self.assertRaises(ValueError):
            Recipe(balance=121)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bad.png"
            self.src.save(path)
            with self.assertRaises(ValueError):
                load_garment(path)

    def test_outline_overrides_level_joints(self):
        from photomaster.core.portrait_tools import shoulder_measurement

        y, x = np.indices((160, 160))
        self.r.shoulders = ((25, 108, 0.99), (135, 108, 0.99))
        for diff in (10, 0, -10):
            mask = np.where(y >= 80 + np.where(x < 80, 0, diff), 255, 0).astype(np.uint8)
            self.r.masks.update(clothes=mask, background=255 - mask)
            self.assertEqual(shoulder_measurement(self.r, self.lm), (diff, "viền áo"))
            for strength in (0, 50, 100):
                stack = build(self.src, (), self.r, self.lm, Recipe(balance=strength))
                matte = np.array(stack.warp_mask(Image.fromarray(mask)))
                edge = (matte > 127).argmax(0)
                self.assertAlmostEqual(edge[126] - edge[34], diff * (1 - strength / 100), delta=1)
                result = np.array(stack.compose(self.src))
                protected = self.r.masks["protect"] > 0
                np.testing.assert_array_equal(result[protected], np.array(self.src)[protected])

    def test_extra_lift_and_old_preset(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.json"
            path.write_text('{"balance":100}')
            self.assertEqual(preset(path).trim, 0)
        self.r.shoulders = ((25, 100, 0.99), (135, 100, 0.99))
        for trim in (4, -4):
            warp = build(self.src, (), self.r, self.lm, Recipe(trim=trim)).warp
            self.assertGreater(trim * warp.dy[100, 135], 0)
            self.assertLess(trim * warp.dy[100, 25], 0)
