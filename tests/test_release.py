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
            self.assertEqual(launch.call_args.args[0][1:], [str(setup.ROOT / "main.py"), "--standalone"])

    def test_bundle_layout(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Thư mục thật" / "PhotoMaster.exe"
            bundle = root / "temporary"
            (bundle / "Icon").mkdir(parents=True)
            (bundle / "Icon" / "app.svg").write_text("default")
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
                self.assertEqual(icon.read_text(), "default")
                icon.write_text("edited")
                self.assertEqual((mod.icons() / "app.svg").read_text(), "edited")
                self.assertEqual((bundle / "Icon" / "app.svg").read_text(), "default")

    def test_source_target(self):
        self.assertTrue(paths.PS_ENTRY.is_file())
        self.assertEqual(paths.PS_ENTRY.name, "PhotoMaster_Photoshop.pyw")
