import importlib.util
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import main
from tools import setup_environment as setup
from photomaster import paths


class Release(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(main.resolve_mode(None, False, lambda: True), "standalone")
        self.assertEqual(main.resolve_mode(None, True, lambda: False), "standalone")
        self.assertEqual(main.resolve_mode(None, True, lambda: True), "photoshop")
        for mode in ("photoshop", "standalone", "setup", "self-test"):
            self.assertEqual(main.resolve_mode(main.parse_args(["--" + mode]), True, None), mode)

    @patch("subprocess.Popen")
    def test_setup_routes(self, launch):
        with patch.object(setup.config, "FROZEN", True):
            setup.run_app("Photoshop")
            self.assertEqual(launch.call_args.args[0], [sys.executable, "--photoshop"])
            self.assertEqual(launch.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        with patch.object(setup.config, "FROZEN", False):
            setup.run_app("Standalone")
            self.assertEqual(
                launch.call_args.args[0][1:], [str(setup.ROOT / "main.py"), "--standalone"]
            )

    def test_bundle_layout(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Thư mục thật" / "PhotoMaster.exe"
            bundle = root / "temporary"
            (bundle / "Icon").mkdir(parents=True)
            (bundle / "Icon" / "app.svg").write_text("default")
            (bundle / "Icon/tools").mkdir()
            (bundle / "Icon/tools/brush.svg").write_text("brush")
            (bundle / "Icon/icons.json").write_text("{}")
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle), create=True),
                patch.object(sys, "executable", str(exe)),
                patch.dict(os.environ, LOCALAPPDATA=str(root / "user")),
            ):
                spec = importlib.util.spec_from_file_location("test_paths", paths.__file__)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                self.assertEqual(mod.APP_DIR, exe.parent)
                self.assertEqual(mod.PS_ENTRY, exe)
                self.assertEqual(mod.RESOURCES, bundle)
                self.assertFalse(mod.LOG_DIR.is_relative_to(bundle))
                icon = mod.icons() / "app.svg"
                self.assertEqual((icon.parent / "tools/brush.svg").read_text(), "brush")
                self.assertTrue((icon.parent / "icons.json").exists())
                self.assertEqual(icon.read_text(), "default")
                icon.write_text("edited")
                self.assertEqual((mod.icons() / "app.svg").read_text(), "edited")
                self.assertEqual((bundle / "Icon" / "app.svg").read_text(), "default")

    def test_source_target(self):
        self.assertTrue(paths.PS_ENTRY.is_file())
        self.assertEqual(paths.PS_ENTRY.name, "PhotoMaster_Photoshop.pyw")


class IconTests(unittest.TestCase):
    def test_paths_and_fallback(self):
        from photomaster import icon_catalog as catalog

        with patch.dict(
            catalog.FILES, {"test": "tools/brush.svg", "bad": "../Icon/app.svg", "invalid": 1}
        ):
            self.assertEqual(catalog.asset("test").name, "brush.svg")
            self.assertIsNone(catalog.asset("bad"))
            self.assertIsNone(catalog.asset("invalid"))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "icons.json"
            path.write_text("{broken")
            self.assertEqual(catalog.mapping(path), {})

    def test_setup_rasters(self):
        import base64
        from photomaster import icon_catalog as catalog
        from tools import setup_window as setup

        data = catalog.mapping(catalog.DEFAULT / "setup.json")
        with patch.object(setup.tk, "TkVersion", 8.6), patch.object(setup.tk, "PhotoImage") as photo:
            for key in ("app", "folder", "settings", "apply", "install", "log", "close"):
                self.assertTrue(base64.b64decode(data[key]).startswith(b"\x89PNG"))
                setup.setup_icon(None, key)
                self.assertEqual(photo.call_args.kwargs["data"], data[key])
            photo.side_effect = setup.tk.TclError("broken")
            self.assertIsNone(setup.setup_icon(None, "app"))
