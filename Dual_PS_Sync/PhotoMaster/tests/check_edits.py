"""Run directly with python tests/check_preferences.py. No desktop or Photoshop needed."""

import sys, os, types, tempfile
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules["mediapipe"] = types.SimpleNamespace()
for name in ("winreg", "win32api", "win32gui", "win32con", "win32event", "winerror"):
    sys.modules[name] = types.SimpleNamespace()
from PySide6.QtWidgets import QApplication, QFileDialog
from photomaster.standalone.window import StandaloneWindow
from photomaster.photoshop.window import PhotoshopWindow, PhotoshopBridge

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
for method in ("_start_ps_auto_launcher", "_start_ps_lifecycle_watcher", "_start_ps_f2_listener"):
    setattr(PhotoshopWindow, method, lambda self: None)
PhotoshopBridge.start_server = lambda **kwargs: None


def opened(cls=StandaloneWindow):
    window = cls()
    window.show()
    app.processEvents()
    return window


import numpy as np
from PIL import Image
from photomaster.core.body_regions import Regions
from photomaster.ui.automatic_tools import ToolsDialog
from PySide6.QtWidgets import QMessageBox


def fail(*args):
    raise AssertionError(args[1:])


QMessageBox.warning = fail
with (
    tempfile.TemporaryDirectory() as tmp,
    patch("photomaster.ui.preferences.location", return_value=Path(tmp) / "test.json"),
):
    w = opened()
    w.chk_cut.setChecked(False)
    p = Path(tmp) / "ảnh.png"
    im = Image.new("RGB", (100, 100), (65, 55, 45))
    im.save(p)
    entry = w.session.sources.local(p)
    s = w.session
    s.local_identity = entry.identity
    s.paths = [str(p)]
    lm = dict(lx=33, rx=66, ly=30, ry=30, chin_y=60, top_y=5, face_count=1)
    w._accept_preview(np.array(im), lm)
    r = Regions({k: np.full((100, 100), 255, np.uint8) for k in ("face", "neck", "protect")}, [], (), 1)
    s.analysis = (entry.identity, r)
    w.modes["light"].click()
    assert s.automatic and s.layer_preview and w.recipe.auto == ("light",)
    dlg = ToolsDialog(w, w.recipe, im, lm, r, False)
    assert dlg.recipe().auto == ("light",)
    assert dlg.sliders["light"].value() == w.recipe.light == 16
    dlg.sliders["light"].setValue(10)
    assert dlg.recipe().light == 10 and not dlg.recipe().auto
    dlg.auto_fields["light"].click()
    assert dlg.recipe().light == 16
    dlg.reject()
    w.step(-1)
    assert s.automatic is None and not w.modes["light"].isChecked()
    w.step(1)
    assert s.automatic
    w.modes["saturation"].click()
    w.portrait_sliders["light"].setValue(7)
    assert w.recipe.light == 7 and w.recipe.auto == ("saturation",)
    assert w.portrait_values["light"].text() == "7%"
    w.portrait_values["light"].setValue(12)
    assert w.recipe.light == 12 and w.recipe.auto == ("saturation",)
    slider = w.portrait_sliders["light"]
    slider.setSliderDown(True)
    slider.setSliderPosition(13)
    slider.setSliderDown(False)
    app.processEvents()
    assert w.recipe.light == 13 and w.portrait_values["light"].text() == "13%"
    w.portrait_sliders["light"].setValue(7)
    from photomaster.core.portrait_tools import build

    expected = build(im, (), r, lm, w.recipe).compose(im)
    assert s.layer_preview.tobytes() == expected.tobytes() == s.combined().compose(im).tobytes()
    data = dict(w._read_controls(), cut_engine=0)
    with patch("photomaster.standalone.renderer.extract_preview_landmarks", return_value=lm):
        output, _ = w.renderer.process(p, data, None, lambda: False)
        assert expected.getpixel((50, 50)) == output.getpixel((output.width // 2, output.height // 2))
    w.chk_batch.setChecked(True)
    w.modes["balance"].click()
    assert "balance" in w.recipe.auto
    assert w.portrait_values["balance"].text() == "Auto"
    w.chk_batch.setChecked(False)
    assert "balance" not in w.recipe.auto
    w._forget_mask()
    s.local_identity = entry.identity
    w._accept_preview(np.array(im), lm)
    assert s.automatic
    proj = str(p.with_suffix(".pmproj"))
    QFileDialog.getSaveFileName = lambda *a: (proj, "")
    QFileDialog.getOpenFileName = lambda *a: (proj, "")
    w.project(True)
    w.sld_move_x.setValue(10)
    w.dpi_input.setText("600")
    w.project(False)
    assert w.dpi_input.text() == "300"
    assert w.sld_move_x.value() == 0 and s.automatic
    assert w.portrait_sliders["light"].value() == 7
    w.reset_portrait()
    assert not w.recipe.active and s.automatic is None
    print("PASS automatic, fine tuning, undo/redo, batch isolation, drafts and project")
