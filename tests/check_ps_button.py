"""Exercise the Qt preview button with a simulated UXP connection."""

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
callbacks = {}
bridge.start_server = lambda **kw: callbacks.update(kw)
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

import numpy as np
from PySide6.QtWidgets import QMessageBox
from photomaster.photoshop import renderer
from PySide6.QtTest import QTest

from unittest.mock import patch

w.showMinimized()
app.processEvents()
with patch.object(w, "run_process") as export:
    callbacks["on_show_app"]()
    QTest.qWait(80)
    assert not w.isMinimized()
    export.assert_not_called()
print("PASS panel show restores the window without exporting")
errors = []
QMessageBox.critical = lambda *args: errors.append(args[2])
w._sync_timer.stop()
w._foreground = lambda: False
w._on_tune_preview_changed = lambda *args: None
w.session.document_id = 5
w.session.document_state = 3
w.session.preview = np.zeros((100, 120, 3), dtype=np.uint8)
source = Image.new("RGB", (120, 100), "gray")
p = Path(test_profile.name) / "input.png"
source.save(p)
w.session.sources.photoshop((5, 3), p)
renderer.extract_preview_landmarks = lambda a: dict(
    face_count=1, lx=45, rx=75, ly=40, ry=40, chin_y=75
)
calls = []


def execute(self, job, items, c, **kw):
    calls.append(job)
    json.dumps(c)
    if job == "docinfo":
        return json.dumps(dict(bridge=8, id=5, history=3, count=1, name="a.psd"))
    if job == "snapshot":
        source.save(c["backupPath"])
        return json.dumps(dict(state=3))
    if items == ["BACKUP"]:
        if not c.get("selectionOnly"):
            source.save(c["backupPath"])
        if c.get("maskPath"):
            Path(c["maskPath"]).write_bytes(bytes([255]) * 120 * 90)
        return json.dumps(dict(state=3, selection=dict(x=0, y=10, w=120, h=90)))
    assert items == ["PORTRAIT"]
    assert c["previewPath"] and not c.get("folder") and not c.get("keep") and not c.get("reopen")
    if mode == "error":
        raise ValueError("test UXP failure")
    if mode == "missing":
        return ""
    if mode == "slow":
        from photomaster.runtime import _stop_requested

        for _ in range(200):
            if _stop_requested():
                raise InterruptedError
            time.sleep(0.01)
    if c.get("cafCachePath"):
        Path(c["cafCachePath"]).write_bytes(bytes(c["spec"]["w"] * c["spec"]["h"] * 3))
    Image.new("RGB", (c["spec"]["w"], c["spec"]["h"]), "gold").save(c["previewPath"])
    return ""


mode = "normal"
bridge.run_pipeline = execute
w.combo.setCurrentText("4x6")
w.sld_dist.setValue(15)


def click():
    calls.clear()
    w.ps_render.click()
    for _ in range(300):
        app.processEvents()
        time.sleep(0.01)
        if (
            not w._preview_grabbing
            and not w._running
            and (not w._worker_thread or not w._worker_thread.is_alive())
        ):
            break
    QTest.qWait(50)
    assert not errors, errors
    assert not w._running and w.right.isEnabled()


for cut, caf in [(False, False), (False, True), (True, False), (True, True)]:
    w.chk_cut.setChecked(cut)
    w.caf_enabled.setChecked(caf)
    click()
    assert w.ps_render.text().startswith("Đang xem") and not errors
print("PASS PS preview with/without CAF and cutout")
from contextlib import nullcontext

w.chk_cut.setChecked(False)
w.caf_enabled.setChecked(True)
w.sld_dist.setValue(10)
w.sld_move_x.setValue(20)
click()
assert w.session.caf_patch is not None, w.status.text()
dest = Path(test_profile.name) / "dest.jpg"


class Export:
    def run_pipeline(self, job, items, c, **kw):
        assert c.get("cafPatch") and c.get("cafBlend") and not c.get("cafSelection")
        assert Path(c["cafPatch"]).read_bytes() == w.session.caf_patch[1]
        return str(dest)


with patch("photomaster.photoshop.renderer.output_path", return_value=nullcontext(dest)):
    data = dict(w._read_controls(), expected_id=5, history=3)
    result = w.renderer.process(Export(), data)
    if result.backup:
        Path(result.backup).unlink(missing_ok=True)
print("PASS PS proof to export reuses CAF pixels")
w._finish_ps_view.__globals__["extract_preview_landmarks"] = renderer.extract_preview_landmarks
w.session.preview = None
w.session.document_id = 0
click()
assert "snapshot" in calls and sum(j.startswith("render_") for j in calls) == 1, calls
print("PASS single click loads document and renders once")
old = w.canvas.current.cacheKey()
for mode, reason in (("error", "test UXP failure"), ("missing", "PNG")):
    click()
    assert reason in w.status.text(), w.status.text()
    assert w.canvas.current.cacheKey() == old
    assert not app.activeModalWidget()
print("PASS recover without hidden dialog or losing preview")
w.PROOF_MS = 120
mode = "slow"
click()
assert "dừng" in w.status.text(), w.status.text()
w.PROOF_MS = 45000
mode = "normal"
click()
assert w.ps_render.text().startswith("Đang xem")
print("PASS timeout and retry")

from photomaster.photoshop.mask_exchange import Exchange, MaskDialog, apply_region
from PIL import Image
from PySide6.QtTest import QTest

with patch.object(w, "_foreground", return_value=False), patch.object(w, "_probe_document") as probe:
    w._document_changed(False, True)
    probe.assert_not_called()
with patch.object(w, "_foreground", return_value=True), patch.object(w, "_probe_document") as probe:
    w._document_changed(True, True)
    probe.assert_not_called()
    w._document_changed(False, True)
    probe.assert_called_once()

def exchange_reply(self, job, items, cfg, **kw):
    pair = dict(copy=22, layer=2, source=5, state=3, w=200, h=320)
    if job == "thumbnail":
        Path(cfg["backupPath"]).write_bytes(bytes(300))
        return json.dumps(dict(state=3, rgb=True, w=10, h=10))
    if job == "mask_start":
        assert Path(cfg["path"]).stat().st_size == 64000
        return json.dumps(pair)
    if job == "mask_read":
        Path(cfg["path"]).write_bytes(bytes([128])*64000)
        return json.dumps(dict(pair, revision=7))
    assert job == "mask_finish" and cfg["revision"] == 7
    return json.dumps(dict(applied=True))


def wait_ready(dialog):
    for _ in range(250):
        QTest.qWait(10)
        if not dialog.busy:
            return
    raise AssertionError("Mask dialog timed out")


w._manual_sync = True
with patch.object(bridge, "run_pipeline", exchange_reply):
    assert bridge().thumbnail(Path(test_profile.name)/"small.png", (5, 3)).size == (10, 10)
    ex = Exchange((5, 3), Image.new("L", (200, 320), 255), "test")
    dlg = MaskDialog(w, ex, lambda mask: mask)
    dlg.show()
    wait_ready(dlg)
    assert ex.pair and ex.mask.size == (200, 320)
    dlg.submit("sample")
    wait_ready(dlg)
    dlg.submit("apply")
    wait_ready(dlg)
    assert dlg.result_data.getextrema() == (128, 128)
    assert dlg.result_data.size == ex.mask.size
    try:
        apply_region(types.SimpleNamespace(layers=[types.SimpleNamespace(box=(0,0,20,20))]),
                     0, dlg.result_data)
    except ValueError:
        pass
    else:
        raise AssertionError("Out-of-bounds region accepted")
print("PASS sync gates, thumbnail and Qt mask round trip")
w.close()
