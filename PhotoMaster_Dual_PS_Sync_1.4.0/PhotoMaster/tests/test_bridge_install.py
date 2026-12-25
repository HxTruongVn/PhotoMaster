import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import bridge_install as bridge
from tools import setup_window as ui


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
        wizard = ui.Wizard.__new__(ui.Wizard)
        wizard.plugin_dir = None
        from unittest.mock import Mock

        wizard.root = Mock()
        wizard.bridge_path = Mock()
        wizard.link = Mock()
        wizard.locate = Mock()
        with patch.object(ui.filedialog, "askdirectory", return_value=str(custom)):
            wizard.locate_bridge()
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
