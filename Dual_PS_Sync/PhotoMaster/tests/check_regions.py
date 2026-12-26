import os, sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PIL import Image
from photomaster.core.layers import LayerStack
from photomaster.ui.region_editor import RegionEditor

app = QApplication([])
image = Image.new("RGB", (120, 100), (100, 100, 100))
original = LayerStack((1, 2), image.size)
dlg = RegionEditor(None, image, original)
dlg.show()
app.processEvents()


def stroke():
    editor = app.activeModalWidget()
    c = editor.canvas
    QTest.mouseClick(c, Qt.LeftButton, pos=c.rect().center())
    assert c.a.any()
    c.step()
    assert not c.a.any()
    c.step(True)
    editor.accept()


QTimer.singleShot(30, stroke)
dlg.paint()
assert dlg.selection.getbbox()
dlg.create_layer()
assert dlg.result.getpixel((60, 50)) == (120, 120, 120)
dlg.opacity.setValue(50)
assert dlg.result.getpixel((60, 50)) == (110, 110, 110)
dlg.show_layer.click()
assert dlg.result.tobytes() == image.tobytes()
dlg.back.click()
assert dlg.result.getpixel((60, 50)) == (110, 110, 110)
dlg.remove.click()
assert not dlg.stack.layers
dlg.back.click()
assert dlg.stack.layers
dlg.reject()
assert not original.layers
print("PASS Qt brush, undo, opacity, visibility, removal and cancel")

from unittest.mock import patch
from tempfile import TemporaryDirectory
import types

sys.modules.setdefault("mediapipe", types.SimpleNamespace())
from photomaster.core.session import EditSession
from photomaster.standalone.renderer import StandaloneRenderer
from photomaster.photoshop.renderer import PhotoshopRenderer

session = EditSession()
data = dict(
    choice="4x6", target_dpi=100, sld_dist=25, sld_y=60, auto_level=False, chk_cut=False, cut_engine=0
)
lm = dict(face_count=1, lx=45, rx=75, ly=40, ry=40)
with (
    TemporaryDirectory() as tmp,
    patch("photomaster.standalone.renderer.extract_preview_landmarks", return_value=lm),
):
    file = Path(tmp) / "ảnh thử.png"
    image.save(file)
    entry = session.sources.local(file)
    renderer = StandaloneRenderer(session)
    session.layer_stack = LayerStack(entry.identity, image.size, dlg.stack.layers)
    out, _ = renderer.process(file, data, (255, 255, 255), lambda: False)
    raw, _ = renderer.process(file, dict(data, folder_mode=True), (255, 255, 255), lambda: False)
    assert out.tobytes() != raw.tobytes()
    file.write_bytes(file.read_bytes() + b" ")
    try:
        renderer.process(file, data, (255, 255, 255), lambda: False)
    except ValueError:
        pass
    else:
        raise AssertionError("stale layers applied")
    image.save(file)
    session.sources.photoshop((1, 2), file)
    session.layer_stack = dlg.stack

    class Bridge:
        def run_pipeline(self, job, items, cfg, timeout):
            assert items == ["PORTRAIT"]
            assert len(cfg["regions"]) == 1 and Path(cfg["regions"][0]["alpha"]).exists()
            image.save(cfg["previewPath"])

    data.update(
        preview=True,
        expected_id=1,
        history=2,
        srgb=True,
        refine=False,
        rot_tune=0,
        bright_tune=0,
        contrast_tune=0,
        caf=False,
        sharp=False,
        psd=True,
        chk_reopen=False,
        save_dir=tmp,
    )
    with patch("photomaster.photoshop.renderer.extract_preview_landmarks", return_value=lm):
        assert PhotoshopRenderer(session).process(Bridge(), data).preview
print("PASS standalone render, batch isolation, stale identity, Photoshop job payload")
