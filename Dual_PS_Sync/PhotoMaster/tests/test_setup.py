from contextlib import ExitStack, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from tools import installation as cfg, setup_environment as env, setup_window as ui


class SetupTests(unittest.TestCase):
    def test_relocate(self):
        with TemporaryDirectory() as folder:
            base = Path(folder) / "Bộ ảnh 01 & 02"
            base.mkdir()
            marker = base / "location"
            marker.write_text(cfg.identity(base), encoding="ascii")
            self.assertTrue(cfg.matches(marker, base))
            after = base.rename(Path(folder) / "Thư mục mới")
            self.assertFalse(cfg.matches(after / "location", after))

    def test_custom_ps(self):
        with TemporaryDirectory() as folder, patch.object(cfg, "ROOT", Path(folder)):
            app = cfg.ROOT / "Ứng dụng Adobe" / "Photoshop.exe"
            app.parent.mkdir()
            app.touch()
            cfg.set_photoshop(app)
            self.assertEqual(cfg.chosen_photoshop(), str(app.resolve()))
            app.unlink()
            self.assertIsNone(cfg.chosen_photoshop())
            with self.assertRaises(ValueError):
                cfg.set_photoshop(cfg.ROOT / "other.exe")

    def test_command_uses_current_folder(self):
        cmd = ui.installer_command(True)
        self.assertIn(str(cfg.ROOT / "tools" / "setup_environment.py"), cmd)
        self.assertIn("--ready-only", cmd)
        self.assertNotIn("--ready-only", ui.installer_command(False))

    @patch.object(env, "run_app")
    @patch.object(env, "prepare")
    @patch.object(env, "setup_lock", return_value=nullcontext())
    def test_first_run_and_verified_bridge(self, lock, prepare, run):
        with patch.object(cfg, "bridge_ready", return_value=False):
            with self.assertRaises(SystemExit):
                env.launch("Photoshop", True)
            run.assert_not_called()
            env.launch("Standalone", True)
            run.assert_called_once_with("Standalone")
        with patch.object(cfg, "bridge_ready", return_value=True):
            env.launch("Photoshop", True)
            run.assert_called_with("Photoshop")

    def test_check_never_opens_application(self):
        with (
            patch.object(env, "setup_lock", return_value=nullcontext()),
            patch.object(env, "prepare"),
            patch.object(env, "run_app") as run,
        ):
            env.launch("Standalone", True, "check")
            run.assert_not_called()

    def test_wizard_states_without_desktop(self):
        root = Mock()
        root.winfo_screenheight.return_value = 768
        root.winfo_screenwidth.return_value = 1366
        root.winfo_reqwidth.return_value = 640
        root.winfo_reqheight.return_value = 550
        root.winfo_x.return_value = root.winfo_y.return_value = 100
        with ExitStack() as stack:
            for name in [
                "tk.Frame",
                "tk.Radiobutton",
                "tk.Label",
                "tk.Button",
                "tk.StringVar",
                "ttk.Entry",
                "ttk.Combobox",
                "ttk.Progressbar",
                "threading.Thread",
            ]:
                stack.enter_context(patch("tools.setup_window." + name))
            run = stack.enter_context(patch.object(ui, "run_app"))
            stack.enter_context(patch.object(cfg, "bridge_ready", return_value=False))
            window = ui.Wizard(root, "Standalone")
            self.assertTrue(window.busy)
            window.mode.get.return_value = "Standalone"
            window.finish(2)
            self.assertFalse(window.ready)
            window.uxp.pack_forget.assert_called()
            window.action()
            self.assertTrue(window.busy)
            run.assert_not_called()
            window.mode.get.return_value = "Photoshop"
            window.plugin_dir = None
            window.choose_bridge = Mock(return_value=False)
            window.finish(0)
            window.action()
            window.choose_bridge.assert_called_once()
            run.assert_not_called()
            window.sync_bridge = Mock(side_effect=lambda folder, after: after())
            window.run_job = Mock(side_effect=lambda label, fn, done: done(fn(None)))
            window.plugin_dir = ui.jobs.bridge.SOURCE
            window.finish(0)
            window.action()
            run.assert_called_once_with("Photoshop")
            self.assertTrue(window.waiting)
            window.dispatch("connected", True)
            self.assertFalse(window.waiting)
