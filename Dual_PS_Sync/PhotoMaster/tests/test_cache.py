import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from PIL import Image
from photomaster.core.image_cache import ImageCache
from photomaster.core.image_normalizer import read_rgb, SRGB
from tools import setup_environment as setup


class CacheTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "Ảnh 01.png"
        self.cache = ImageCache(limit=1)

    def test_orientation_and_resolution(self):
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (1000, 500), "red").save(self.path, exif=exif, icc_profile=SRGB.tobytes())
        first = self.cache.local(self.path)
        self.assertEqual(first.rgb().size, (500, 1000))
        self.assertEqual(first.rgb(True).size, (320, 640))
        self.assertIs(first, self.cache.local(self.path))
        self.assertTrue((first.directory / "session.json").exists())
        Image.new("L", (5, 8), 0).save(self.path)
        second = self.cache.local(self.path)
        self.assertFalse(first.directory.exists())
        self.assertEqual(second.rgb().size, (5, 8))

    def test_alpha_and_16bit(self):
        Image.new("RGBA", (5, 5), (255, 0, 0, 0)).save(self.path)
        self.assertEqual(read_rgb(self.path).getpixel((0, 0)), (255, 255, 255))
        Image.new("I;16", (10, 10), 32896).save(self.path)
        self.assertEqual(read_rgb(self.path).getpixel((0, 0)), (128, 128, 128))

    def test_ps_full_png_mask(self):
        Image.new("RGB", (1600, 200)).save(self.path)
        src = self.cache.photoshop((8, 20), self.path)
        self.assertEqual(src.path.read_bytes(), self.path.read_bytes())
        mask = Image.new("L", (1600, 200), 155)
        self.cache.mask(src.identity, mask)
        self.cache.mask(src.identity, mask, True)
        self.assertTrue((src.directory / "mask.png").exists())
        self.assertTrue((src.directory / "mask_edit.png").exists())
        self.cache.mask(src.identity, None, True)
        self.assertFalse((src.directory / "mask_edit.png").exists())
        self.assertIsNone(self.cache.get((8, 21)))

    def test_corrupt_input_is_never_published(self):
        self.path.write_bytes(b"not a png")
        with self.assertRaises(OSError):
            self.cache.local(self.path)
        self.assertFalse(self.cache.entries)


class BootstrapTests(unittest.TestCase):
    @patch.object(setup, "command", return_value=True)
    @patch.object(setup, "PY")
    def test_ready_env_no_install(self, py, command):
        py.exists.return_value = True
        setup.prepare()
        self.assertFalse(any("install" in c.args for c in command.call_args_list))

    @patch.object(setup, "command")
    @patch.object(setup, "PY")
    def test_missing_packages(self, py, command):
        py.exists.return_value = True
        command.side_effect = lambda *args, **opts: not (setup.CHECK in args and opts.get("quiet"))
        setup.prepare()
        self.assertEqual(sum("install" in c.args for c in command.call_args_list), 1)

    @patch.object(setup, "command", return_value=False)
    @patch.object(setup, "PY")
    def test_uxp_check_only_never_installs(self, py, command):
        py.exists.return_value = True
        with self.assertRaises(SystemExit):
            setup.prepare(ready_only=True)
        self.assertFalse(any("install" in c.args for c in command.call_args_list))

    @patch.object(setup, "command", return_value=True)
    @patch.object(setup.venv, "EnvBuilder")
    def test_create_when_absent(self, builder, command):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".venv"
            with (
                patch.object(setup, "ENV", env),
                patch.object(setup, "PY", env / "Scripts" / "python.exe"),
            ):
                setup.prepare()
            builder.assert_called_once_with(with_pip=True)
            builder.return_value.create.assert_called_once_with(env)
