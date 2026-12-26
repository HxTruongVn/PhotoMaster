import json
import queue
import shutil
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from tools import (
    bridge_admin,
    bridge_install as bridge,
    setup_environment as env,
    setup_window as ui,
)


def wizard_stub():
    w = ui.Wizard.__new__(ui.Wizard)
    for name in (
        "root",
        "link",
        "bridge_path",
        "note",
        "progress",
        "status",
        "refresh",
    ):
        setattr(w, name, Mock())
    w.root.winfo_id.return_value = 123
    w.busy = w.stopped = w.waiting = False
    w.ready = True
    w.scan_id = 0
    w.events = queue.Queue()
    return w


def pump(w, until=None):
    deadline = time.monotonic() + 3
    while not (until() if until else not w.busy):
        if time.monotonic() > deadline:
            raise AssertionError("worker did not respond")
        w.poll()
        time.sleep(0.005)


class SetupJobs(unittest.TestCase):
    def test_bridge_permission_wait(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            target = root / "Adobe Photoshop 2027" / "Plug-ins" / "PhotoMasterBridge"
            shutil.copytree(bridge.SOURCE, target)
            manifest = target / "manifest.json"
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            data["version"] = "3.9.0"
            manifest.write_text(json.dumps(data))
            w = wizard_stub()
            w.plugin_dir = target
            attempts, answers = [], []
            started, resume = threading.Event(), threading.Event()
            mkdir = Path.mkdir

            def deny(path, *a, **kw):
                if path.name.startswith(".pm-stage-"):
                    attempts.append(threading.get_ident())
                    if len(attempts) == 1:
                        raise PermissionError()
                return mkdir(path, *a, **kw)

            def elevated(folder, owner):
                self.assertEqual(owner, 123)
                started.set()
                self.assertTrue(resume.wait(4))
                bridge.copy_files(folder)
                return True

            with (
                patch.object(bridge, "CONFIG", root / "state" / "bridge.json"),
                patch.object(env, "setup_lock", return_value=nullcontext()),
                patch.object(Path, "mkdir", deny),
                patch.object(bridge_admin, "request", side_effect=elevated),
                patch.object(
                    ui.messagebox,
                    "askokcancel",
                    side_effect=lambda *a, **kw: (
                        answers.append(threading.get_ident()) or True
                    ),
                ),
                patch.object(ui.messagebox, "showinfo"),
                patch.object(ui.messagebox, "showerror") as errors,
            ):
                w.require_bridge()
                try:
                    pump(w, started.is_set)
                    count = w.root.after.call_count
                    for _ in range(5):
                        w.poll()
                    self.assertEqual(w.root.after.call_count, count + 5)
                    self.assertTrue(w.busy)
                    self.assertEqual(bridge.version(target), "3.9.0")
                    self.assertEqual(len(attempts), 1)
                    self.assertNotEqual(attempts[0], threading.get_ident())
                    self.assertEqual(answers, [threading.get_ident()] * 2)
                finally:
                    resume.set()
                pump(w)
                errors.assert_not_called()
                self.assertTrue(bridge.identical(target))
                self.assertEqual(
                    bridge.version(next((root / "state/backups/Bridge").iterdir())),
                    "3.9.0",
                )
                self.assertFalse(list(target.parent.glob(".pm-stage-*")))

    def test_cancel_blocks_launch(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(ui.messagebox, "askokcancel", return_value=False),
        ):
            w = wizard_stub()
            w.plugin_dir = Path(d) / "PhotoMasterBridge"
            launch = Mock()
            w.require_bridge(launch)
            pump(w)
            launch.assert_not_called()
            self.assertFalse(w.plugin_dir.exists())

    def test_bounded_poll(self):
        w = wizard_stub()
        for _ in range(60):
            w.events.put(("line", "log"))
        w.poll()
        self.assertEqual(w.events.qsize(), 36)

    def test_admin_timeout(self):
        kernel = Mock()
        kernel.WaitForSingleObject.return_value = 258
        with self.assertRaises(TimeoutError):
            bridge_admin.wait_copy(kernel, 8)
        kernel.WaitForSingleObject.assert_called_once_with(8, 120000)

    def test_lock_timeout(self):
        lock = Mock()
        lock.locking.side_effect = OSError()
        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict("sys.modules", msvcrt=lock),
            patch.object(env, "ROOT", Path(d)),
            patch.object(env.time, "monotonic", side_effect=[0, 7]),
            self.assertRaises(TimeoutError),
            env.setup_lock(),
        ):
            self.fail()
