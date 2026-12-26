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

state = dict(bridge=8, id=0, count=0, name="")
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
    if job == "selection":
        assert items == ["read_selection"]
        Path(config["path"]).write_bytes(bytes([0, 120, 255, 0, 0, 240]))
        return json.dumps(
            dict(id=state["id"], state=state["history"], width=64, height=90, x=7, y=8, w=3, h=2)
        )
    return json.dumps(state)


bridge.run_pipeline = execute


def wait():
    for n in range(300):
        app.processEvents()
        if not w._preview_grabbing and w._probe_token is None:
            return
        time.sleep(0.01)
    raise AssertionError


from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest


def click_canvas():
    QTest.mouseClick(w.canvas, Qt.LeftButton, pos=QPoint(2, 2))
    wait()


w.activateWindow()
app.processEvents()
if w.is_mini:
    w.toggle_mini_ui()
w._on_uxp_connection(True)
QTest.qWait(350)
assert w._sync_timer.isActive(), (w.is_mini, w.isActiveWindow(), app.applicationState())
wait()
calls.clear()
assert w.testAttribute(Qt.WA_ShowWithoutActivating)
w._probe_document()
wait()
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
    from PySide6.QtWidgets import QWidget

    other = QWidget()
    other.show()
    other.activateWindow()
    QTest.qWait(50)
    for n in range(150):
        state.update(history=10 + n)
    state.update(id=52)
    QTest.qWait(850)
    assert calls == [] and w.session.document_id == 51
    w.activateWindow()
    QTest.qWait(320)
    wait()
    assert w.session.document_id == 52 and w.session.document_state == 159, calls
    assert [j for j, _, _ in calls] == ["docinfo", "snapshot", "docinfo"]
    calls.clear()
    QTest.qWait(850)
    wait()
    assert calls and all(job == "docinfo" for job, _, _ in calls)
    calls.clear()
    w._needs_check = True
    click_canvas()
    assert [j for j, _, _ in calls] == ["docinfo"]
    print("PASS inactive for 150 edits, automatic foreground snapshot, repeated metadata only")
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
    QTest.qWait(250)
    wait()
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
    from PySide6.QtCore import QTimer

    def accept_mask():
        dlg = app.activeModalWidget()
        assert dlg.overlay.isChecked()
        assert dlg.stack.layers[-1].box == (8, 8, 10, 10)
        assert dlg.stack.layers[-1].mask.getpixel((0, 0)) == 120
        dlg.accept()

    original_edit = w._edit_regions

    def open_mask(imported):
        QTimer.singleShot(40, accept_mask)
        original_edit(imported)

    w._edit_regions = open_mask
    w.import_mask_btn.trigger()
    wait()
    w.activateWindow()
    QTest.qWait(200)
    wait()
    assert w.session.layer_stack and w._sync_timer.isActive()
    print("PASS mask opens editor and foreground sync resumes")
    received = []
    w._edit_regions = lambda imported: received.append(imported)
    w.import_mask_btn.trigger()
    wait()
    assert received[0].size == (64, 90) and received[0].getbbox() == (8, 8, 10, 10)
    assert received[0].getpixel((8, 8)) == 120 and received[0].getpixel((9, 9)) == 240
    from photomaster.core.layers import LayerStack, adjust

    w.session.layer_stack = LayerStack((53, 161), (64, 90)).add(
        Image.new("RGB", (64, 90)), received[0], "test", adjust("Độ sáng", 10)
    )
    state.update(history=162)
    w.import_mask_btn.trigger()
    wait()
    assert len(received) == 2 and w.session.layer_stack.identity == (53, 162)
    print("PASS selection offset, soft mask, layer retained across selection history")
    state.update(id=0, count=0, name="")
    w.btn_grab_ps.click()
    wait()
    assert w.session.document_id == 0 and w.canvas.current is None
    print("PASS stale F2 refresh without export, closed tab cleared on demand")
    other.close()
    w.close()
