import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from PIL import Image
from photomaster.core import project
from photomaster.core.layers import LayerStack, adjust
from photomaster.core.portrait_tools import clothing_alpha, resolve, Recipe, ShoulderWarp
from photomaster.core.body_regions import Regions
from photomaster.core.batch_regions import BatchRegions
from photomaster.core.resources import compact


class Edits(TestCase):
    def setUp(self):
        self.src = Image.new("RGB", (100, 100), (80, 50, 50))
        self.mask = Image.new("L", self.src.size, 255)
        self.r = Regions(
            {k: np.array(self.mask) for k in ("face", "hair", "clothes")}, ["Thiếu vai"], (), 0.95
        )
        self.r.masks["protect"] = np.zeros((100, 100), np.uint8)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_project(self):
        path = Path(self.tmp.name) / "ảnh.pmproj"
        delta = np.ones((10, 10), np.float32)
        auto = LayerStack(
            (1, 2),
            self.src.size,
            warp=ShoulderWarp(delta, delta),
            warp_guard=Image.new("L", self.src.size),
            extension=self.mask,
        )
        manual = LayerStack((1, 2), self.src.size).add(
            self.src, self.mask, "Độ sáng", adjust("Độ sáng", 20)
        )
        state = (
            (0, ("13x18", "300", True, "Trắng", "2772D0"), True, False),
            Recipe(auto=("light",)),
            auto,
            manual,
            (self.mask, None),
            ((1, 2), np.array(self.mask)),
        )
        project.save(path, self.src, state)
        restored = project.load(path, self.src, (2, 3))
        self.assertEqual(restored[:2], state[:2])
        self.assertEqual(restored[2].identity, (2, 3))
        np.testing.assert_array_equal(restored[2].warp.dx, delta)
        self.assertEqual(restored[3].compose(self.src).tobytes(), manual.compose(self.src).tobytes())
        self.assertEqual(restored[5][0], (2, 3))
        with self.assertRaises(ValueError):
            project.load(path, Image.new("RGB", self.src.size), (2, 3))
        with self.assertRaises(ValueError):
            project.save(path.with_suffix(".jpg"), self.src, state)

    def test_clothing(self):
        orig = Image.new("L", self.src.size)
        orig.paste(255, (25, 25, 75, 75))
        guard = Image.new("L", self.src.size)
        guard.putpixel((22, 45), 255)
        extra = clothing_alpha(orig, self.mask, self.mask, guard, 4)
        self.assertEqual(extra.getbbox(), (21, 21, 79, 79))
        self.assertEqual(extra.getpixel((22, 45)), 0)
        self.assertEqual(clothing_alpha(orig, self.mask, self.mask, guard, 0).getbbox(), orig.getbbox())
        self.assertEqual(
            LayerStack((), orig.size, extension=extra).subject_mask(orig).getpixel((22, 46)), 255
        )

    def test_replay(self):
        stack = LayerStack((), self.src.size)
        for _ in range(2):
            stack = stack.add(stack.compose(self.src), self.mask, "Độ sáng", adjust("Độ sáng", 50))
        changed, result = stack.update(0, visible=False).replay(self.src)
        self.assertEqual(result.getpixel((0, 0))[0], 120)
        self.assertEqual(result.tobytes(), changed.compose(self.src).tobytes())

    def test_dynamic(self):
        r = Recipe(auto=("light",))
        self.assertGreater(resolve(r, self.src, self.r).light, 0)
        self.assertLess(resolve(r, Image.new("RGB", self.src.size, "white"), self.r).light, 0)

    def test_auto_region_pixels(self):
        from photomaster.core.portrait_tools import build

        masks = self.r.masks
        masks["face"][:] = masks["hair"][:] = 0
        masks["neck"] = np.zeros_like(masks["face"])
        masks["face"][30:65, 30:70] = 255
        masks["neck"][65:72, 40:60] = 255
        masks["hair"][10:30, 30:70] = 255
        src = Image.new("RGB", (100, 100), (174, 147, 142))
        src.paste((46, 46, 46), (30, 10, 70, 30))
        for key in ("light", "saturation", "hair"):
            r = Recipe(auto=(key,))
            self.assertGreater(getattr(resolve(r, src, self.r), key), 0)
            out = build(src, (), self.r, {}, r).compose(src)
            for point in [(50, 20), (50, 40), (50, 69), (2, 2)]:
                expected = point == (50, 20) if key == "hair" else point in [(50, 40), (50, 69)]
                self.assertEqual(src.getpixel(point) != out.getpixel(point), expected, (key, point))

    def test_auto_neutral(self):
        auto = Recipe(auto=("light", "saturation", "hair"))
        self.assertFalse(resolve(auto, Image.new("RGB", self.src.size, (165, 165, 165)), self.r).active)
        self.assertFalse(resolve(auto, Image.new("RGB", self.src.size, (200, 158, 145)), self.r).active)

    def test_optional_pose(self):
        b = BatchRegions(
            dict(
                save_dir=self.tmp.name,
                save_regions=False,
                auto_level=False,
                manual_rot_override=False,
                recipe=Recipe(shirt=-30),
            )
        )
        b.start(1, "x.jpg")
        with patch("photomaster.core.body_regions.analyze", return_value=self.r):
            self.assertTrue(b.process(self.src, np.asarray(self.src), {}, {}).layers)

    def test_compact(self):
        with patch("os.cpu_count", return_value=2):
            self.assertTrue(compact())

    def test_move_manual(self):
        from photomaster.core.layers import remap_edits

        mask = Image.new("L", self.src.size)
        mask.paste(255, (30, 35, 40, 45))
        dx = np.ones((100, 100), np.float32) * 4
        warp = ShoulderWarp(dx, dx * 0)
        auto = LayerStack((), self.src.size, warp=warp, warp_guard=Image.new("L", self.src.size))
        manual = LayerStack((), self.src.size).add(self.src, mask, "Độ sáng", adjust("Độ sáng", 10))
        updated, masks = remap_edits(None, auto, manual, (mask, None))
        self.assertEqual(updated.layers[0].box, (26, 35, 36, 45))
        restored, masks = remap_edits(auto, None, updated, masks)
        self.assertEqual(restored.layers[0].box, manual.layers[0].box)
