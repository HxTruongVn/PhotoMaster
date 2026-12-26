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
from photomaster.ui.preferences import load, write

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


with (
    tempfile.TemporaryDirectory() as tmp,
    patch(
        "photomaster.ui.preferences.location",
        side_effect=lambda local: Path(tmp) / ("standalone.json" if local else "photoshop.json"),
    ),
):
    dest = Path(tmp) / "Thư mục ảnh 01"
    dest.mkdir()
    w = opened()
    assert not w.save_dir
    with patch.object(QFileDialog, "getExistingDirectory", return_value=str(dest)):
        assert w.ensure_destination()
    assert load(w.preferences.shared)["save_dir"] == str(dest)
    w.combo.setCurrentText("4x6")
    w.dpi_input.setText("600")
    w.bg_mode._buttons["Tùy chỉnh"].click()
    w.hex_input.setText("FF8833")
    w.sld_dist.setValue(27)
    w.sections["regions"].click()
    w.body_box.moveSplitter(502, 1)
    panel_width = w.panel_width
    assert panel_width != 456
    w.output_dialog.restore(dict(paper="13×18", crop_print="test.pyw", kb=125, copies=3))
    w.physical.setChecked(True)
    w.hair_fit.setChecked(True)
    w.cut_engine.setCurrentIndex(w.cut_engine.findData(3))
    w.sld_alpha.setValue(86)
    w.theme_combo.setCurrentIndex(1)
    w.keep_mask.setChecked(True)
    w.chk_reopen.setChecked(False)
    w.toggle_mini_ui()
    w.move(75, 65)
    w.close()
    w = opened()
    assert w.save_dir == str(dest)
    assert w.sections["regions"].isChecked() and w.panel_width == panel_width
    assert w.hair_fit.isChecked() and w.physical.isChecked() and w.cut_engine.currentData() == 3
    assert (
        w._read_controls()["kb"] == 125
        and "crop_print" not in w._read_controls()
        and "paper" not in w._read_controls()
    )
    assert w.is_mini and w.dpi_input.text() == "600" and w.combo.currentText() == "4x6"
    assert w.sld_dist.value() == 27 and w.keep_mask.isChecked() and not w.chk_reopen.isChecked()
    assert w.sld_alpha.value() == 86 and w.theme_combo.currentIndex() == 1
    assert w.bg_mode.currentText() == "Tùy chỉnh" and w.hex_input.text() == "FF8833"
    bounds = w.screen().availableGeometry()
    assert w.width() == 240 and w.height() == 36, w.size()
    assert w.x() == max(bounds.left(), bounds.right() + 1 - 240 - 160) and w.y() == bounds.top(), (
        w.geometry()
    )
    w.toggle_mini_ui()
    w.settings.show()
    w.save_defaults.click()
    w.dpi_input.setText("200")
    w.close()
    w = opened()
    assert not w.remember_settings.isChecked() and w.dpi_input.text() == "600"
    w.remember_settings.setChecked(True)
    w.dpi_input.setText("240")
    w.close()
    w = opened()
    assert w.dpi_input.text() == "240"
    dest.rename(dest.with_name("Đã chuyển"))
    with patch.object(QFileDialog, "getExistingDirectory", return_value="") as ask:
        assert not w.ensure_destination() and ask.called
    w.close()
    print("PASS folder, cancel, controls, mini position, pinned defaults, remember last")
    ps = opened(PhotoshopWindow)
    assert ps.save_dir == str(dest) and not ps.is_mini
    ps.ps_options["psd"].setChecked(True)
    ps.start_mode.setCurrentIndex(2)
    ps.close()
    ps = opened(PhotoshopWindow)
    assert ps.is_mini and ps.ps_options["psd"].isChecked()
    ps.start_mode.setCurrentIndex(3)
    ps.close()
    ps = opened(PhotoshopWindow)
    assert ps.isMaximized() and not ps.is_mini
    ps.close()
    print("PASS separate Photoshop profile, forced Mini and maximized")
    (Path(tmp) / "output.json").unlink()
    file = Path(tmp) / "standalone.json"
    file.write_text("{", encoding="utf-8")
    w = opened()
    assert list(Path(tmp).glob("*.bad-*.json")) and not w.save_dir
    w.close()
    write(
        file, dict(version=1, last=dict(x=80000, y=-90000, dpi="bad", opacity=-100, save_dir="relative"))
    )
    w = opened()
    assert (
        not w.save_dir
        and w.dpi_input.text() == "300"
        and app.primaryScreen().availableGeometry().contains(w.pos())
    )
    w.close()
    print("PASS corrupt JSON backup, invalid values and missing monitor")
