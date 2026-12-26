import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageChops
from photomaster.core.layers import LayerStack, adjust


class TestLayers(unittest.TestCase):
    def setUp(self):
        self.im = Image.new("RGB", (160, 130), (100, 50, 10))
        self.empty = LayerStack((12, 34), self.im.size)
        self.mask = Image.new("L", self.im.size)
        self.mask.paste(255, (50, 51, 88, 97))

    def test_guard_context_and_exact_boundary(self):
        guard = Image.new("L", self.im.size)
        guard.paste(1, (60, 60, 70, 70))

        def op(image, box):
            self.assertEqual(image.size, (86, 94))
            image.paste((255, 0, 0), (0, 0, *image.size))
            return image.crop(box)

        stack = self.empty.add(self.im, self.mask, "red", op, guard)
        out = stack.compose(self.im)
        expected = self.im.copy()
        expected.paste((255, 0, 0), (50, 51, 88, 97))
        expected.paste((100, 50, 10), (60, 60, 70, 70))
        self.assertIsNone(ImageChops.difference(out, expected).getbbox())
        self.assertEqual(self.im.getpixel((52, 52)), (100, 50, 10))

    def test_stack(self):
        stack = self.empty.add(self.im, self.mask, "light", adjust("Độ sáng", 50))
        self.assertEqual(stack.compose(self.im).getpixel((51, 51)), (150, 75, 15))
        for opts in [dict(visible=False), dict(opacity=0), {}]:
            self.assertEqual(stack.update(0, **opts).compose(self.im).tobytes(), self.im.tobytes())
        self.assertEqual(len(stack.layers), 1)
        with TemporaryDirectory() as tmp:
            from photomaster.photoshop.portrait import export

            patch = export(stack, tmp)[0]
            self.assertNotIn("rgb", patch)
            self.assertEqual(patch["amount"], 50)
            raster = export(self.empty.add(self.im, self.mask, "copy", adjust("Sao chép vùng", 0)), tmp)[
                0
            ]
            self.assertEqual(Path(raster["rgb"]).stat().st_size, 38 * 46 * 3)
            self.assertEqual(Path(patch["alpha"]).read_bytes(), bytes([255]) * 38 * 46)

    def test_empty_invalid(self):
        for mask in [Image.new("L", self.im.size), Image.new("L", (2, 3))]:
            with self.assertRaises(ValueError):
                self.empty.add(self.im, mask, "", None)
        with self.assertRaises(ValueError):
            self.empty.add(self.im, self.mask, "", None, self.mask)
        with self.assertRaises(ValueError):
            self.empty.add(self.im, self.mask, "", lambda *a: self.im)

    def test_png_and_soft_edge(self):
        template = Image.new("RGBA", (38, 46), (200, 150, 110, 128))
        self.mask.putpixel((50, 51), 128)
        stack = self.empty.add(self.im, self.mask, "shirt", adjust("Mẫu PNG", 0, template))
        self.assertEqual(stack.compose(self.im).getpixel((50, 51)), (125, 75, 35))
        self.assertEqual(stack.compose(self.im).getpixel((49, 51)), (100, 50, 10))
