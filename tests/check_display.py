"""Run directly with python tests/check_preferences.py. No desktop or Photoshop needed."""

import sys, os, types, tempfile
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules["mediapipe"] = types.SimpleNamespace()
for name in ("winreg", "win32api", "win32gui", "win32con", "win32event", "winerror"):
    sys.modules[name] = types.SimpleNamespace()
from PySide6.QtWidgets import QApplication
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


with (
    tempfile.TemporaryDirectory() as tmp,
    patch(
        "photomaster.ui.preferences.location",
        side_effect=lambda local: Path(tmp) / ("standalone.json" if local else "photoshop.json"),
    ),
):
    from photomaster.ui.display import Desktop, MINI, corner
    from PySide6.QtCore import QRect, QPoint
    from PySide6.QtWidgets import QWidget

    assert corner(QRect(-1920, 40, 1920, 1040), 160) == QPoint(-400, 40)
    assert corner(QRect(80, 0, 300, 400), 600) == QPoint(80, 0)
    w = opened()
    from PySide6.QtCore import Qt

    assert not w.windowFlags() & Qt.FramelessWindowHint
    w.resize(530, 620)
    app.processEvents()
    assert w.width() == 530 and w.body_box.orientation() == Qt.Vertical
    w.grab().save("/tmp/pm-small.png")
    w.resize(940, 680)
    app.processEvents()
    assert w.body_box.orientation() == Qt.Horizontal
    w.grab().save("/tmp/pm-wide.png")
    assert list(w.sections) == ["spec", "frame", "background", "color", "regions"]
    w.resize(1920, 1010)
    app.processEvents()
    assert 420 <= w.body_box.sizes()[1] <= 480
    w.sections["background"].click()
    assert not w.edit_mask_btn.isVisible() and w.sld_dist.isVisible()
    w.sections["regions"].click()
    assert w.region_btn.isVisible() and w.auto_btn.isVisible()
    w.sections["background"].click()
    w.sld_bright_tune.setValue(11)
    w.sld_move_x.setValue(8)
    w._reset_tune_sliders()
    assert w.sld_bright_tune.value() == 11 and w.sld_move_x.value() == 0
    w.sld_move_x.setValue(6)
    w.reset_color()
    assert w.sld_move_x.value() == 6 and w.sld_bright_tune.value() == 0
    from PySide6.QtTest import QTest

    QTest.mouseDClick(w.sld_move_x, Qt.LeftButton)
    assert w.sld_move_x.value() == 0
    w.resize(940, 680)
    app.processEvents()
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeySequence

    w.activateWindow()
    w.canvas.setFocus()
    app.processEvents()
    assert w.title_bar.isAncestorOf(w.btn_pick_preview)
    assert w.left.isAncestorOf(w.undo_btn)
    assert w.main_container.isAncestorOf(w.external_button)
    assert not w.btn_grab_ps.isVisible()
    w.set_status("Đã lưu ảnh", "green")
    app.sendEvent(w.btn_pick_preview, QEvent(QEvent.Enter))
    assert "Ctrl+O" in w.status_bar.currentMessage() and w.status.text() == "Đã lưu ảnh"
    app.sendEvent(w.btn_pick_preview, QEvent(QEvent.Leave))
    assert not w.status_bar.currentMessage() and w.status.isVisible()
    app.sendEvent(w.zoom_in, QEvent(QEvent.Enter))
    w.set_status("Lỗi ghi ảnh", "red")
    app.sendEvent(w.zoom_in, QEvent(QEvent.Leave))
    assert w.status.text() == "Lỗi ghi ảnh" and not w.status_bar.currentMessage()
    QTest.keySequence(w, QKeySequence("Ctrl+="))
    assert w.canvas.zoom == 1.25
    QTest.keySequence(w, QKeySequence("Ctrl+0"))
    assert w.canvas.zoom == 1
    QTest.keyPress(w, Qt.Key_F3)
    assert w.canvas.compare
    QTest.keyRelease(w, Qt.Key_F3)
    assert not w.canvas.compare
    with patch.object(w, "project") as project:
        QTest.keySequence(w, QKeySequence("Ctrl+S"))
        project.assert_called_once_with(True)
        QTest.keySequence(w, QKeySequence("Ctrl+L"))
        project.assert_called_with(False)
        w.more.setEnabled(False)
        QTest.keySequence(w, QKeySequence("Ctrl+S"))
        assert project.call_count == 2
        w.more.setEnabled(True)
    w.output_dialog.show()
    w.combo.setCurrentText("4x6")
    w.output_dialog.kb.setValue(60)
    app.processEvents()
    assert w._read_controls()["kb"] == 60 and "paper" not in w._read_controls()
    w.output_dialog.close()
    ext = w.external_apps
    ext.show()
    app.processEvents()
    path = Path(tmp) / "Test Ảnh.pyw"
    path.touch()
    ext.target.setText(str(path))
    ext.name.setText("Thử")
    ext.commit("add")
    ext.name.setText("Đổi")
    ext.commit("edit")
    assert ext.items[0]["name"] == "Đổi"
    with patch(
        "photomaster.ui.external_apps.QProcess.startDetached", return_value=(True, 42)
    ) as run:
        ext.launch()
        assert run.call_args.args[1] == [str(path)]
    ext.show()
    from PySide6.QtWidgets import QMessageBox

    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        ext.commit("remove")
    assert path.exists() and not ext.items
    ext.close()
    assert w.display_mode.currentData() == "normal"
    w.pin_button.click()
    assert w.display_mode.currentData() == "always"
    w.pin_button.click()
    assert w.display_mode.currentData() == "normal"
    w.resize(750, 580)
    w.move(0, 22)
    app.processEvents()
    standard = w.geometry()
    w.btn_main_toggle.click()
    app.processEvents()
    print(
        "mini",
        w.geometry(),
        [c.geometry() for c in (w.btn_main_toggle, w.btn_mini_run, w.btn_close)],
    )
    assert w.windowFlags() & Qt.FramelessWindowHint
    assert w.size() == MINI
    for b in (w.btn_main_toggle, w.btn_mini_run, w.btn_close):
        assert b.isVisible() and w.title_bar.rect().contains(b.geometry())
    assert not w.main_container.isVisible()
    w.grab().save("/tmp/mini411.png")
    w.mini_inset.setValue(178)
    assert w.x() == w.screen().availableGeometry().right() + 1 - 240 - 178
    w.btn_main_toggle.click()
    app.processEvents()
    assert w.geometry() == standard, (w.geometry(), standard)
    w.close()
    w = opened()
    assert w.mini_inset.value() == 178
    w.close()
    print("PASS 240x36, title actions, restored standard bounds, inset and negative monitors")
    ps = opened(PhotoshopWindow)
    ps.display.timer.stop()
    ps.resize(530, 680)
    ps.activateWindow()
    app.processEvents()
    assert ps.btn_grab_ps.isVisible() and not ps.main_container.horizontalScrollBar().maximum()
    with patch.object(ps.btn_grab_ps, "click") as grab, patch.object(ps.ps_render, "click") as proof:
        QTest.keySequence(ps, QKeySequence("Ctrl+Shift+O"))
        QTest.keySequence(ps, QKeySequence("Ctrl+P"))
        grab.assert_called_once()
        proof.assert_called_once()
    ps.resize(940, 680)
    assert ps.display_mode.currentData() == "smart" and ps.auto_mini.isChecked()
    other = QWidget()
    other.show()
    other.activateWindow()
    app.processEvents()
    follow = ps.display.apply
    with patch("photomaster.ui.display.native_pin") as pin:
        ps._editing_mask = True
        follow(Desktop(True))
        assert not ps.is_mini
        ps._editing_mask = False
        follow(Desktop(True))
        app.processEvents()
        assert ps.is_mini and ps.size() == MINI and not ps._sync_timer.isActive()
        pin.assert_called_with(ps, True, 0)
        follow(Desktop(other=666))
        pin.assert_called_with(ps, False, 666)
        follow(Desktop(minimized=True))
        app.processEvents()
        assert ps.isMinimized()
        follow(Desktop(True))
        app.processEvents()
        assert not ps.isMinimized() and ps.is_mini
        ps.showMinimized()
        follow(Desktop(minimized=True))
        follow(Desktop(True))
        assert ps.isMinimized()
        ps.showNormal()
        ps.toggle_mini_ui()
        ps.auto_mini.setChecked(False)
        follow(Desktop())
        follow(Desktop(True))
        assert not ps.is_mini
        ps.display_mode.setCurrentIndex(2)
        follow(Desktop())
        assert ps.display.active_top
        ps.display_mode.setCurrentIndex(0)
        follow(Desktop(True))
        assert not ps.display.active_top
        ps.close_with_ps.setChecked(False)
        ps._photoshop_exited()
        assert ps.isVisible()
        ps.close()
        ps = opened(PhotoshopWindow)
        assert ps.display_mode.currentData() == "normal" and not ps.close_with_ps.isChecked()
        ps.close()
    print(
        "PASS smart pin, pause, minimize, manual minimize, close preference, always and normal modes"
    )
