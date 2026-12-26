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
import threading, time, socket
from PySide6.QtTest import QTest
from photomaster.runtime import _CANCEL_RUN, _stop_requested


def wait(condition, timeout=2.5):
    until = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < until, "window failed to recover"
        QTest.qWait(15)
        time.sleep(0.005)
    app.processEvents()


w._sync_timer.stop()
w._foreground = lambda: False


def begin(work):
    w._running = True
    w._set_run_button("DỪNG", "#ff0000", True)
    w._bg_worker = work
    w._launch_job({})


def transport(_):
    try:
        srv.request_pipeline("export", ["PORTRAIT"], {}, timeout=180)
    except (InterruptedError, ConnectionError):
        pass


for disconnect in (False, True):
    a, b = socket.socketpair()
    srv._client_sock = a
    srv._connected.set()
    srv.on_connection_changed = w._on_uxp_connection
    begin(transport)
    b.settimeout(1)
    assert b"run_pipeline" in b.recv(2048)
    if disconnect:
        srv._close_client(a)
    else:
        w.btn.click()
        assert b"abort" in b.recv(2048)
    wait(lambda: not w._running)
    assert w.btn.isEnabled() and w.right.isEnabled() and w.left.isEnabled()
    assert not _CANCEL_RUN.is_set() and not srv._pending
    srv._close_client(a)
    b.close()
print("PASS silent Bridge and socket loss unlock controls")
gate = threading.Event()
old = []


def stuck(_):
    gate.wait(8)
    old.append(_stop_requested())
    w.after(0, w.filename.setText, "STALE")


begin(stuck)
w._on_uxp_connection(False)
wait(lambda: not w._running)
assert w.btn.isEnabled() and w.right.isEnabled()
gate.set()
wait(lambda: not w._worker_thread.is_alive())
assert old == [True] and w.filename.text() != "STALE"
print("PASS late result ignored, worker stays cancelled")
begin(lambda _: None)
wait(lambda: not w._running)
assert w.right.isEnabled()
gate.clear()
begin(stuck)
w.close()
wait(lambda: not w.isVisible())
gate.set()
wait(lambda: not w._worker_thread.is_alive())
print("PASS close during stuck export")
w = Window()
w.show()
w._preview_grabbing = True
w.close()
wait(lambda: not w.isVisible())
print("PASS close during missing preview callback")
