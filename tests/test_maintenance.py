from contextlib import nullcontext
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
from tools import maintenance as m, setup_environment as env, installation, bridge_install as bridge
from build.source_zip import bundle


class Maintenance(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = bundle()
        cls.next = cls.files.copy()
        rev = "99.1.2"
        manifest = json.loads(cls.next["PhotoMasterBridge/manifest.json"])
        manifest["version"] = rev
        cls.next["PhotoMasterBridge/manifest.json"] = json.dumps(manifest).encode()
        cls.next["photomaster/__init__.py"] = f'__version__ = "{rev}"'.encode()
        cls.next["tools/new.py"] = b"x=1"
        cls.next.pop(m.INDEX)
        cls.next[m.INDEX] = json.dumps(
            dict(
                id="photomaster-source", version=rev, files={k: m.digest(v) for k, v in cls.next.items()}
            )
        ).encode()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.src = self.base / "Mã nguồn"
        self.dst = self.base / "Ảnh & Studio 01"
        self.src.mkdir()
        m.transaction(self.src, self.files)
        m.install(self.src, self.dst)
        self.user = self.dst / "ảnh.pmproj"
        self.user.write_bytes(b"private")

    def test_cycle(self):
        self.assertTrue(m.installed(self.dst))
        m.update(self.dst, self.next)
        self.assertEqual(m.snapshot(self.dst), self.next)
        old = m.read_zip(self.dst / m.BACKUP)
        m.update(self.dst, old, True)
        self.assertEqual(m.snapshot(self.dst), self.files)
        self.assertFalse((self.dst / "tools/new.py").exists())
        kept, backup = m.uninstall(self.dst)
        self.assertFalse(kept)
        self.assertFalse((self.dst / "main.py").exists())
        self.assertEqual(self.user.read_bytes(), b"private")
        self.assertEqual(m.snapshot(self.src), self.files)

    def test_preserve(self):
        custom = self.dst / "Icon/app.svg"
        custom.write_bytes(b"mine")
        with self.assertRaises(ValueError):
            m.update(self.dst, self.next)
        self.assertIn("Icon/app.svg", m.remove(self.dst))
        self.assertEqual(custom.read_bytes(), b"mine")
        with self.assertRaises(ValueError):
            m.remove(self.src)

    def test_no_overwrite(self):
        (self.dst / "tools/new.py").write_text("mine")
        with self.assertRaises(ValueError):
            m.update(self.dst, self.next)
        with self.assertRaises(ValueError):
            m.install(self.src, self.dst)
        self.assertEqual((self.dst / "tools/new.py").read_text(), "mine")

    def test_invalid_zip(self):
        path = self.base / "update.zip"
        path.write_bytes(m.pack({**self.files, "main.py": b"x=123"}))
        with self.assertRaises(ValueError):
            m.read_zip(path)
        with ZipFile(path, "w") as z:
            z.writestr("PhotoMaster/../main.py", b"bad")
        with self.assertRaises(ValueError):
            m.read_zip(path)
        self.assertFalse((self.base / "main.py").exists())
        with self.assertRaises(ValueError):
            m.update(self.dst, self.files)

    def test_rollback_write_error(self):
        original = m.write

        def fault(path, data):
            if path.name == "new.py":
                raise OSError("disk full")
            original(path, data)

        with patch.object(m, "write", side_effect=fault), self.assertRaises(OSError):
            m.update(self.dst, self.next)
        self.assertEqual(m.snapshot(self.dst), self.files)
        self.assertFalse((self.dst / m.BACKUP).exists())

    def test_bridge(self):
        with patch.object(bridge, "CONFIG", self.base / "bridge.json"):
            folder = self.base / "PhotoMasterBridge"
            bridge.install(folder)
            (folder / "other.txt").write_text("other")
            backup = m.detach_bridge(folder)
            self.assertTrue(bridge.identical(backup))
            self.assertFalse(bridge.valid(folder))
            self.assertTrue((folder / "other.txt").exists())

    def test_env(self):
        p = self.dst / ".venv"
        p.mkdir()
        (p / "pyvenv.cfg").touch()
        with self.assertRaises(ValueError):
            m.detach_env(self.dst)
        (p / ".pm-location").write_text(installation.identity(self.dst))
        _, backup = m.uninstall(self.dst)
        self.assertTrue((backup / "pyvenv.cfg").exists())
        self.assertFalse(p.exists())

    def test_repair_failure(self):
        p = self.dst / ".venv"
        p.mkdir()
        (p / "pyvenv.cfg").write_text("old")

        def fail(_):
            p.mkdir()
            raise OSError("offline")

        with (
            patch.object(env, "ROOT", self.dst),
            patch.object(env, "ENV", p),
            patch.object(env, "setup_lock", return_value=nullcontext()),
            patch.object(m, "ensure_closed"),
            patch.object(env, "prepare", side_effect=fail),
            self.assertRaises(OSError),
        ):
            env.launch("Standalone", action="repair")
        self.assertEqual((p / "pyvenv.cfg").read_text(), "old")
