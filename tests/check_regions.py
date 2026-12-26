import os, sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt, QEvent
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


from photomaster.ui.icons import icon, decorate
from photomaster.icon_catalog import FILES

assert all(not icon(key).isNull() for key in FILES)
tools = {b.property("toolKey"): b for b in dlg.findChildren(QPushButton) if b.property("toolKey")}
assert len(tools) == 9 and all(
    b.width() == 36 and b.height() == 36 and b.accessibleName() and not b.text() for b in tools.values()
)
assert not dlg.canvas.tolerance.isVisible() and dlg.size_slider.isVisible()
tools["wand"].click()
app.processEvents()
assert dlg.canvas.tolerance.isVisible() and not dlg.size_slider.isVisible()
app.sendEvent(tools["wand"], QEvent(QEvent.Enter))
assert "Đũa thần (W)" in dlg.hint.text()
app.sendEvent(tools["wand"], QEvent(QEvent.Leave))
tools["zoom"].click()
old = dlg.canvas.scale
QTest.mouseClick(dlg.canvas, Qt.LeftButton, pos=dlg.canvas.rect().center())
assert dlg.canvas.scale > old and not dlg.canvas.a.any()
tools["hand"].click()
assert not dlg.canvas.operation_box.isVisible()
dlg.canvas.fit()
tools["brush"].click()
fallback = decorate(dlg, QPushButton("Cọ"), "missing_test", True)
assert fallback.text() == "Cọ" and fallback.icon().isNull()
print("PASS SVG catalog, compact tools, contextual controls, hover hints, zoom and text fallback")


def stroke():
    editor = dlg
    c = editor.canvas
    QTest.mouseClick(c, Qt.LeftButton, pos=c.rect().center())
    assert c.a.any()
    dlg.step()
    assert not c.a.any()
    dlg.step(True)


dlg.paint()
stroke()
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

from photomaster.ui.mask_editor import MaskEditor
from photomaster.core.selection import contiguous, combine, refine
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QWidget
import numpy as np
import types

rgb = np.full((100, 120, 3), [50, 90, 160], dtype=np.uint8)
rgb[:, 40:80] = [55, 95, 165]
original_pixels = rgb.copy()
assert contiguous(rgb, [(10, 20)], 4)[20].sum() == 40 * 255
assert contiguous(rgb, [(10, 20)], 5)[20].sum() == 120 * 255
assert contiguous(rgb, [(10, 20), (55, 22)], 4, True)[20].sum() == 80 * 255
assert np.array_equal(rgb, original_pixels)
a = np.zeros((20, 20), np.uint8)
a[5:15, 5:15] = 255
assert refine(a, "expand", 2).sum() > a.sum() > refine(a, "contract", 2).sum()
assert 0 < refine(a, "feather", 2)[5, 5] < 255
assert combine(a, 255 - a, "intersect").max() == 0
assert combine(a, a, "subtract").max() == 0
assert combine(a, 255 - a, "add").min() == 255
print("PASS similar blues, connected range, sweep, source integrity and edge operations")


def show(editor):
    editor.show()
    app.processEvents()
    c = editor.canvas
    c.setFocus()
    return c


def point(x, y):
    return (c.origin + QPoint(x, y) * c.scale).toPoint()


def key(k, mods=Qt.NoModifier):
    QTest.keyClick(c, k, mods)
    app.processEvents()


def click(x, y, mods=Qt.NoModifier):
    QTest.mouseClick(c, Qt.LeftButton, mods, point(x, y))


mask = MaskEditor(None, rgb, np.zeros(rgb.shape[:2], np.uint8), (255, 255, 255))
c = show(mask)
c.tolerance.setValue(3)
key(Qt.Key_W)
assert c.tool == "wand"
click(10, 30)
assert c.a[30, 10] == 255 and c.a[30, 50] == 0
click(100, 30, Qt.ShiftModifier)
assert c.a[30, 100] == 255
click(10, 30, Qt.AltModifier)
assert c.a[30, 10] == 0 and c.a[30, 100] == 255
key(Qt.Key_L, Qt.ShiftModifier)
assert c.tool == "polygon"
for x, y in [(10, 10), (50, 10), (50, 50), (10, 50)]:
    click(x, y)
key(Qt.Key_Return)
assert c.a[30, 30] == 255
click(20, 20)
key(Qt.Key_Escape)
assert not c.points and mask.isVisible()
key(Qt.Key_D, Qt.ControlModifier)
assert not c.a.any()
key(Qt.Key_Z, Qt.ControlModifier)
assert c.a.any()
key(Qt.Key_I, Qt.ControlModifier | Qt.ShiftModifier)
assert c.a[30, 30] == 0
key(Qt.Key_D, Qt.ControlModifier)
key(Qt.Key_L)
QTest.mousePress(c, Qt.LeftButton, pos=point(20, 20))
QTest.mouseMove(c, point(60, 20))
QTest.mouseMove(c, point(60, 60))
QTest.mouseRelease(c, Qt.LeftButton, pos=point(20, 60))
assert c.a[40, 40] == 255
key(Qt.Key_E)
click(40, 40)
assert not c.a[40, 40]
key(Qt.Key_B)
click(40, 40)
assert c.a[40, 40]
before = c.a.copy()
QTest.keyPress(c, Qt.Key_Space)
QTest.mousePress(c, Qt.LeftButton, pos=point(10, 10))
QTest.mouseMove(c, point(25, 25))
QTest.mouseRelease(c, Qt.LeftButton, pos=point(25, 25))
QTest.keyRelease(c, Qt.Key_Space)
assert np.array_equal(before, c.a)
key(Qt.Key_D, Qt.ControlModifier)
key(Qt.Key_W, Qt.ShiftModifier)
assert c.tool == "quick"
click(10, 10)
assert c.a[10, 10] and not c.a[10, 55]
key(Qt.Key_W)
click(55, 10, Qt.ShiftModifier | Qt.AltModifier)
assert not c.a.any()
mask.reject()
print("PASS wand, subtract, add, polygon, cancel, shortcuts, lasso, brush and pan")

from photomaster.core.body_regions import NAMES

parent = QWidget()
parts = {name: np.zeros((10, 12), np.uint8) for name in NAMES}
parts["hair"][:4, :] = 255
regions = types.SimpleNamespace(
    masks=parts, warnings=[], mask=lambda name, size: Image.fromarray(parts[name]).resize(size)
)
parent.session = types.SimpleNamespace(analysis=((1, 2), regions), automatic=None)
region = RegionEditor(parent, image, original)
c = show(region)
key(Qt.Key_A)
click(20, 10)
assert region.selection.getpixel((20, 10)) and not region.selection.getpixel((20, 90))
region.paint(True)
key(Qt.Key_B)
click(20, 10)
assert region.protected
region.step()
assert region.selection and region.protected is None
region.step(True)
region.live.setChecked(True)
QTest.qWait(180)
assert c.effect and not region.stack.layers
assert c.effect.pixelColor(20, 10).red() == 100 and c.effect.pixelColor(50, 10).red() == 120
region.create_layer()
assert region.result.getpixel((20, 10))[0] == 100
region.reject()
print("PASS cached body mask, separate protection, trial preview and layer")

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
