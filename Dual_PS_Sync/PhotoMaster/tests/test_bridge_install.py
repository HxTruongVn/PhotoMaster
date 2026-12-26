import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import bridge_install as bridge
from tools import setup_window as ui
from contextlib import nullcontext
from test_setup_jobs import wizard_stub, pump


class BridgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Ổ ảnh & UXP"
        self.root.mkdir()
        config = patch.object(
            bridge, "CONFIG", Path(temp.name) / "config" / "bridge.json"
        )
        config.start()
        self.addCleanup(config.stop)
        self.folder = bridge.destination(self.root)

    def test_install_and_reuse(self):
        self.assertFalse(self.folder.exists())
        bridge.install(self.folder)
        self.assertEqual(set(p.name for p in self.folder.iterdir()), set(bridge.FILES))
        self.assertEqual(bridge.configured(), self.folder)
        self.assertEqual(bridge.destination(self.folder), self.folder)
        self.assertIsNone(bridge.install(self.folder))
        self.assertFalse((self.folder / "PhotoMasterBridge").exists())
        with patch.object(bridge, "SOURCE", self.root / "App moved"):
            self.assertEqual(bridge.configured(), self.folder)
        (self.folder / "index.html").unlink()
        self.assertIsNone(bridge.configured())

    def test_existing_custom_name_and_manifest(self):
        custom = shutil.copytree(bridge.SOURCE, self.root / "Bridge đã có")
        self.assertEqual(bridge.destination(custom), custom)
        wizard = wizard_stub()
        wizard.plugin_dir = None
        from unittest.mock import Mock

        wizard.bridge_path = Mock()
        wizard.link = Mock()
        wizard.locate = Mock()
        with (
            patch.object(ui.filedialog, "askdirectory", return_value=str(custom)),
            patch("tools.setup_environment.setup_lock", return_value=nullcontext()),
        ):
            wizard.locate_bridge()
            pump(wizard)
        wizard.locate.assert_called_once_with(custom / "manifest.json")
        self.assertEqual(bridge.configured(), custom)

    def test_foreign_directory(self):
        self.folder.mkdir()
        (self.folder / "manifest.json").write_text(json.dumps({"id": "other.plugin"}))
        with self.assertRaises(ValueError):
            bridge.destination(self.root)
        self.assertEqual(len(list(self.folder.iterdir())), 1)

    def test_update_and_backup(self):
        bridge.install(self.folder)
        (self.folder / "other.txt").write_text("preserve")
        (self.folder / "index.html").write_text("old")
        with self.assertRaises(FileExistsError):
            bridge.install(self.folder)
        backup = bridge.install(self.folder, update=True)
        self.assertEqual((backup / "index.html").read_text(), "old")
        self.assertTrue(bridge.identical(self.folder))
        self.assertEqual((self.folder / "other.txt").read_text(), "preserve")

    def test_rollback(self):
        bridge.install(self.folder)
        (self.folder / "index.html").write_text("older")
        with patch.object(bridge, "remember", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                bridge.install(self.folder, update=True)
        self.assertEqual((self.folder / "index.html").read_text(), "older")
        fresh = self.root / "new"
        fresh.mkdir()
        with patch.object(bridge, "remember", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                bridge.install(bridge.destination(fresh))
        self.assertEqual(list(fresh.iterdir()), [])
        self.assertEqual(bridge.configured(), self.folder)

    def test_find_manual_and_repair(self):
        from tools import bridge_targets

        with patch.object(bridge_targets, "roots", return_value=[self.root]):
            shutil.copytree(bridge.SOURCE, self.folder)
            (self.folder / "bridge_panel.js").unlink()
            self.assertEqual(bridge_targets.detect(), [self.folder])
            backup = bridge.install(self.folder, update=True)
            self.assertFalse(backup.is_relative_to(self.root))
            self.assertTrue(bridge.identical(self.folder))
            self.assertFalse((backup / "bridge_panel.js").exists())
            self.assertEqual(bridge_targets.detect(), [self.folder])
            other = shutil.copytree(bridge.SOURCE, self.root / "second")
            self.assertEqual(set(bridge_targets.detect()), {self.folder, other})
            self.assertFalse((self.folder / "PhotoMasterBridge").exists())

    def test_existing_app_update_without_browse(self):
        from unittest.mock import Mock

        bridge.install(self.folder)
        (self.folder / "index.html").write_text("legacy")
        w = wizard_stub()
        w.plugin_dir = self.folder
        w.link = w.bridge_path = Mock()
        with (
            patch.object(ui.filedialog, "askdirectory") as ask,
            patch.object(ui.messagebox, "askokcancel", return_value=True),
            patch.object(ui.messagebox, "showinfo"),
        ):
            with patch(
                "tools.setup_environment.setup_lock", return_value=nullcontext()
            ):
                w.require_bridge()
                pump(w)
            self.assertTrue(bridge.identical(self.folder))
            ask.assert_not_called()

    def test_permission_retry_and_cancel(self):
        from tools import bridge_admin

        original = bridge.copy_files

        def need_permission(folder, commit=None):
            if commit:
                raise PermissionError()
            return original(folder)

        with patch.object(bridge, "copy_files", side_effect=need_permission):
            with self.assertRaises(PermissionError):
                bridge.install(self.folder, elevate=lambda f: False)
            self.assertFalse(self.folder.exists())

            def allow(folder):
                bridge_admin.copy_confirmed(str(folder), bridge_admin.signature())
                return True

            bridge.install(self.folder, elevate=allow)
        self.assertEqual(bridge.configured(), self.folder)
        self.assertTrue(bridge.identical(self.folder))

    def test_partial_write_rollback(self):
        shutil.copytree(bridge.SOURCE, self.folder)
        (self.folder / "index.html").write_text("preserve")
        (self.folder / "file_access.js").unlink()
        replace = bridge.os.replace

        def failing(src, dst):
            if Path(dst).name == "portrait_pipeline.js":
                raise OSError("locked")
            replace(src, dst)

        with (
            patch.object(bridge.os, "replace", side_effect=failing),
            self.assertRaises(OSError),
        ):
            bridge.install(self.folder, update=True)
        self.assertEqual((self.folder / "index.html").read_text(), "preserve")
        self.assertFalse((self.folder / "file_access.js").exists())

    def test_discover_selected_photoshop(self):
        from tools import bridge_targets

        ps = self.root / "Adobe 2027" / "Photoshop.exe"
        ps.parent.mkdir()
        ps.touch()
        base = ps.parent / "Plug-ins"
        folder = shutil.copytree(bridge.SOURCE, base / "PhotoMasterBridge")
        with patch.object(bridge_targets.cfg, "chosen_photoshop", return_value=str(ps)):
            self.assertIn(folder, bridge_targets.detect())

    def test_reject_other_plugin(self):
        (self.root / "manifest.json").write_text('{"id":"xyz"}')
        with self.assertRaises(ValueError):
            bridge.destination(self.root)
