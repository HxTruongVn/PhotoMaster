"""Standalone simulation. Run with python tests/check_modal_preview.py."""

import sys, types, os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if os.getenv("MP_REAL"):
    import mediapipe  # noqa: F401
else:
    sys.modules["mediapipe"] = types.SimpleNamespace()
for name in ["winreg", "win32api", "win32gui", "win32event", "win32con", "winerror"]:
    sys.modules[name] = types.SimpleNamespace(
        CreateMutex=lambda *a: 1, GetLastError=lambda: 0, ERROR_ALREADY_EXISTS=183
    )
from PySide6.QtWidgets import QApplication

app = QApplication([])
from photomaster.photoshop.window import PhotoshopWindow as Window, PhotoshopBridge as bridge
from photomaster.photoshop.websocket_server import _UxpWsServer

for func in ("_start_ps_auto_launcher", "_start_ps_f2_listener", "_start_ps_lifecycle_watcher"):
    setattr(Window, func, lambda self: None)
bridge.start_server = lambda **kw: None
srv = _UxpWsServer.get()
bridge.__init__ = lambda self: None
import tempfile

test_profile = tempfile.TemporaryDirectory()
import photomaster.ui.preferences as preferences

preferences.location = lambda local: Path(test_profile.name) / "test.json"
w = Window()
w.show()
app.processEvents()
srv._connected.set()
import time, json
from PIL import Image

state = dict(bridge=2, id=0, count=0, name="")
calls = []
w._finish_ps_view.__globals__["extract_preview_landmarks"] = lambda a: None


def execute(self, job, items, config, **kw):
    calls.append((job, items, config))
    if job == "open":
        assert items[0] == "open_src"
        state.update(id=51, count=1, name=Path(config["srcPath"]).name, history=9)
    if job == "snapshot":
        assert config["expectedId"] == state["id"] != 0
        Image.new("RGB", (64, 90), "red").save(config["backupPath"])
    return json.dumps(state)


bridge.run_pipeline = execute


def wait():
    for n in range(300):
        app.processEvents()
        if not w._preview_grabbing:
            return
        time.sleep(0.01)
    raise AssertionError


from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest


def click_canvas():
    QTest.mouseClick(w.canvas, Qt.LeftButton, pos=QPoint(2, 2))
    wait()


w._on_uxp_connection(True)
QTest.qWait(350)
assert not calls and not hasattr(w, "_sync_timer")
assert w.testAttribute(Qt.WA_ShowWithoutActivating)
click_canvas()
assert not w.session.document_id
assert [j for j, _, _ in calls] == ["docinfo"]
calls.clear()
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "Ảnh số 1.psd"
    src.touch()
    from PySide6.QtWidgets import QFileDialog

    QFileDialog.getOpenFileNames = lambda *args: ([str(src)], "")
    w._pick_preview_images()
    wait()
    assert w.filename.text() == src.name and w.session.document_id == 51 and not w.session.paths
    assert [x[0] for x in calls] == ["docinfo", "open", "snapshot", "docinfo"], calls
    calls.clear()
    other = Window()
    other.show()
    other.activateWindow()
    QTest.qWait(50)
    for n in range(150):
        state.update(history=10 + n)
    state.update(id=52)
    QTest.qWait(850)
    assert calls == [] and w.session.document_id == 51
    w.activateWindow()
    QTest.qWait(50)
    assert not calls
    click_canvas()
    assert w.session.document_id == 52 and w.session.document_state == 159, calls
    assert [j for j, _, _ in calls] == ["docinfo", "snapshot", "docinfo"]
    calls.clear()
    click_canvas()
    assert not calls
    w._needs_check = True
    click_canvas()
    assert [j for j, _, _ in calls] == ["docinfo"]
    print(
        "PASS no reads on connection, focus or 150 edits; one snapshot on click, unchanged cache reused"
    )
    calls.clear()
    import threading

    started, resume = threading.Event(), threading.Event()

    def pause_check(self, job, items, c, **opts):
        if job == "docinfo":
            started.set()
            resume.wait(2)
        return execute(self, job, items, c, **opts)

    bridge.run_pipeline = pause_check
    w._needs_check = True
    state.update(history=160)
    QTest.mouseClick(w.canvas, Qt.LeftButton, pos=QPoint(2, 2))
    assert started.wait(1)
    other.activateWindow()
    QTest.qWait(60)
    resume.set()
    wait()
    assert [j for j, _, _ in calls] == ["docinfo"] and w._needs_check
    print("PASS switching back during metadata read prevents snapshot")
    w.activateWindow()
    QTest.qWait(50)
    calls.clear()

    busy = [True]

    def simulate(self, job, items, c, **opts):
        if job == "snapshot" and busy[0]:
            calls.append((job, items, c))
            raise RuntimeError("host is in a modal state")
        return execute(self, job, items, c, **opts)

    bridge.run_pipeline = simulate
    old = w.canvas.current
    w.btn_grab_ps.click()
    wait()
    assert w._blocked_by_ps and w.canvas.current is old
    QTest.qWait(1100)
    assert len(calls) == 2, calls
    busy[0] = False
    click_canvas()
    assert not w._blocked_by_ps and w.session.document_state == 160
    assert all(job in ("docinfo", "snapshot") for job, _, _ in calls)
    print("PASS no automatic retry after Crop, explicit click recovers")
    calls.clear()
    state.update(id=53, history=161)
    w._bg_worker(dict(expected_id=52))
    QTest.qWait(100)
    wait()
    assert w.session.document_id == 53 and all(j in ("snapshot", "docinfo") for j, _, _ in calls)
    state.update(id=0, count=0, name="")
    w.btn_grab_ps.click()
    wait()
    assert w.session.document_id == 0 and w.canvas.current is None
    print("PASS stale F2 refresh without export, closed tab cleared on demand")
    other.close()
    w.close()
