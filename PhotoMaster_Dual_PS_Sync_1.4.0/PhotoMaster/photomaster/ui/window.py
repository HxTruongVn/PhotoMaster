"""Common controls, framing feedback, history and mask editor."""

import os
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
    QPushButton,
    QWidget,
)

from photomaster.core.face_analysis import (
    _downscale_preview_frame,
    auto_rotation,
    extract_preview_landmarks,
)
from photomaster.core.framing import crop_parameters, render
from photomaster.core.presets import SPEC_DEFAULT, resolve_preset
from photomaster.core.quality import render_crop_box_preview
from photomaster.core.session import EditSession
from photomaster.runtime import _APP_CLOSING, _CANCEL_RUN, window_title

from . import layout as studio_ui
from .controls import SegmentedButtonGroup, UiSignals
from .theme import THEMES


class StudioWindow(QWidget):
    EXPANDED_WIDTH = 640

    def __init__(self):
        super().__init__()
        self.setWindowTitle(window_title(self.local))
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowOpacity(1.0)
        self.resize(320, 40)
        self.is_mini = True
        self.is_adv_show = False
        self.current_theme = "Sáng"
        self.save_dir = ""
        self.batch_src_dir = ""
        self._drag_offset = QPoint()
        self._is_closing = False
        self._running = False

        self.session = EditSession()
        self._editing_mask = False
        self._want_editor = False
        self._preview_grabbing = False
        self.ui_signals = UiSignals()
        self.ui_signals.call.connect(self._dispatch_call)
        self.ui_signals.delayed_call.connect(self._dispatch_delayed_call)
        self._build_ui()
        self._move_to_top_right()
        self._clamp_to_screen()

    def _on_f2_pressed(self):
        if self._editing_mask:
            return
        if _APP_CLOSING.is_set():
            return
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        if not self._running:
            self.run_process()

    def _build_ui(self):
        studio_ui.build(self, self.local, SPEC_DEFAULT, THEMES, SegmentedButtonGroup)

    def choose_dest(self):
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu", self.save_dir)
        if path:
            if not Path(path).is_dir() or not os.access(path, os.W_OK):
                QMessageBox.warning(self, "Không thể lưu ảnh", "Hãy chọn thư mục có quyền ghi.")
                return False
            self.save_dir = path
            self.drive_combo.setText(path)
            self.preferences.save()
            return True
        return False

    def ensure_destination(self):
        if self.save_dir and Path(self.save_dir).is_dir() and os.access(self.save_dir, os.W_OK):
            return True
        if self.save_dir:
            self.set_status("Thư mục đã lưu không còn khả dụng. Chọn thư mục khác.", "orange")
        return self.choose_dest()

    def compare(self, active):
        self.canvas.compare = active
        self.canvas.update()

    def queue_history(self, *args):
        if not self.restoring:
            self.history_timer.start(300)

    def record(self):
        if self.restoring:
            return
        state = tuple(s.value() for s in self.sliders) + (
            self.chk_auto_level.isChecked(),
            self.session.rotation_overridden,
        )
        if not self.session.history or self.session.history[-1] != state:
            self.session.history.append(state)
            self.session.history = self.session.history[-60:]
            self.session.future.clear()
        self.undo_btn.setEnabled(len(self.session.history) > 1)
        self.redo_btn.setEnabled(bool(self.session.future))

    def step(self, direction):
        self.record()
        if direction < 0 and len(self.session.history) > 1:
            self.session.future.append(self.session.history.pop())
        elif direction > 0 and self.session.future:
            self.session.history.append(self.session.future.pop())
        else:
            return
        state = self.session.history[-1]
        self.restoring = True
        self.chk_auto_level.blockSignals(True)
        self.chk_auto_level.setChecked(state[-2])
        self.chk_auto_level.blockSignals(False)
        for ctrl, value in zip(self.sliders, state):
            ctrl.setValue(value)
        self.session.rotation_overridden = state[-1]
        self.restoring = False
        self.record()
        self._on_tune_preview_changed()

    def apply_style(self):
        self.setStyleSheet(studio_ui.style(THEMES[self.current_theme]))
        from PySide6.QtGui import QColor, QIcon, QPainter

        for b in self.findChildren(QPushButton):
            key = b.property("asset")
            if not key or key in ("app", "export"):
                continue
            pic = studio_ui.icon(key).pixmap(36, 36)
            if pic.isNull():
                continue
            painter = QPainter(pic)
            painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
            painter.fillRect(pic.rect(), QColor(THEMES[self.current_theme]["text"]))
            painter.end()
            b.setIcon(QIcon(pic))

    def eventFilter(self, watched, event):
        if watched is self.title_bar:
            if event.type() == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
                self.cycle_display_state()
                return True
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return True
            if event.type() == QEvent.MouseMove and event.buttons() & Qt.LeftButton:
                self.move(event.globalPosition().toPoint() - self._drag_offset)
                return True
        return super().eventFilter(watched, event)

    def after(self, milliseconds, callback, *args):
        if _APP_CLOSING.is_set():
            return
        if milliseconds <= 0:
            self.ui_signals.call.emit(callback, args)
        else:
            self.ui_signals.delayed_call.emit(milliseconds, callback, args)

    def _dispatch_call(self, callback, args):
        if not _APP_CLOSING.is_set():
            callback(*args)

    def _dispatch_delayed_call(self, milliseconds, callback, args):
        if not _APP_CLOSING.is_set():
            QTimer.singleShot(
                milliseconds, lambda: callback(*args) if not _APP_CLOSING.is_set() else None
            )

    def set_status(self, text, color="gray"):
        colors = {
            "gray": "#aaaaaa",
            "blue": "#3498db",
            "purple": "#9b59b6",
            "green": "#2ecc71",
            "red": "#e74c3c",
            "orange": "#f39c12",
        }
        self.status.setText(text)
        self.status.setToolTip(text)
        if self.current_theme == "Sáng":
            colors.update(
                gray="#445267", green="#147044", orange="#904200", blue="#075aa5", red="#bc2020"
            )
        self.status.setStyleSheet(f"color: {colors.get(color, color)};")
        QTimer.singleShot(0, self._refit_height)

    def _max_screen_height(self):
        screen = QApplication.primaryScreen()
        if screen is None:
            return 720
        return max(480, screen.availableGeometry().height() - 12)

    def _refit_height(self):
        if not self.isMaximized():
            self._clamp_to_screen()

    def _clamp_to_screen(self):
        screen = QApplication.screenAt(self.pos()) or QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = max(avail.left(), min(self.x(), avail.right() - self.width()))
        y = max(avail.top(), min(self.y(), avail.bottom() - self.height()))
        if x != self.x() or y != self.y():
            self.move(x, y)

    def _set_run_button(self, text, color, enabled):
        for ctrl in self.locked_controls:
            ctrl.setEnabled(not self._running)
        if not self._running:
            self.record()
        self.right.setEnabled(not self._running)
        self.left.setEnabled(not self._running)
        self.btn_pick_preview.setEnabled(not self._running)
        self.btn_grab_ps.setEnabled(not self._running)
        self.btn.setText(text)
        self.btn.setEnabled(enabled)
        self.btn.setStyleSheet(
            f"QPushButton#runButton {{ background: {color}; color: white; font-weight: bold; }}"
        )
        self.btn_mini_run.setText(text if enabled else "⏳ ...")
        self.btn_mini_run.setEnabled(enabled)
        self.btn_mini_run.setStyleSheet(
            f"QPushButton#runButton {{ background: {color}; color: white; font-weight: bold; }}"
        )
        self.combo_backup.setEnabled(enabled and not self._running)

    def _move_to_top_right(self, margin_x=150, margin_y=0):
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        self.move(available.right() - self.width() - margin_x, available.top() + margin_y)

    def cycle_display_state(self):
        self.toggle_mini_ui()

    def _sync_mini_button(self):
        self.btn_mini_run.setVisible(self.is_mini)

    def toggle_mini_ui(self):
        if self.isMaximized():
            self.showNormal()
        if not self.is_mini:
            self.standard_size = self.size()
        self.is_mini = not self.is_mini
        self.is_adv_show = not self.is_mini
        for ctrl in [self.main_container, self.connection, *self.bar_controls]:
            ctrl.setVisible(not self.is_mini)
        self._sync_mini_button()
        self.btn_main_toggle.setText("" if self.is_mini else "Photo Master")
        self.layout().activate()
        if self.is_mini:
            self.resize(340, 44)
        else:
            self.resize(self.standard_size)
        self._clamp_to_screen()

    def reset_button(self):
        self._running = False
        if not self.local:
            _CANCEL_RUN.clear()
            if self.preview_kind.text().endswith("Đang tách nền…"):
                QTimer.singleShot(0, self._resume_quick)
        self._sync_mini_button()
        self._set_run_button("Xuất ảnh   F2", "#d35400", True)

    def update_alpha(self, value):
        self.setWindowOpacity(float(value) / 100.0)

    def change_theme(self, theme_name):
        if theme_name in THEMES:
            self.current_theme = theme_name
            self.apply_style()

    def _compute_auto_rotation_deg(self, lm):
        return auto_rotation(lm)

    def _apply_auto_rotation_if_enabled(self, force=False):
        if not force and (not self.chk_auto_level.isChecked() or self.session.rotation_overridden):
            return
        deg = self._compute_auto_rotation_deg(self.session.landmarks)
        self.sld_rot_tune.blockSignals(True)
        self.sld_rot_tune.setValue(deg)
        self.sld_rot_tune.blockSignals(False)
        self.lbl_rot_val.setText(str(deg))

    def _on_auto_level_toggled(self, checked):
        if not checked and not self.session.rotation_overridden:
            self.sld_rot_tune.blockSignals(True)
            self.sld_rot_tune.setValue(0)
            self.sld_rot_tune.blockSignals(False)
            self.lbl_rot_val.setText("0")
            self._on_tune_preview_changed()
        if checked:
            self.session.rotation_overridden = False
            self._apply_auto_rotation_if_enabled(force=True)
            self._on_tune_preview_changed()

    def _on_manual_rot_changed(self, _value):
        self.session.rotation_overridden = True

    def _set_preview_source_frame(self, full_rgb):
        small_rgb = _downscale_preview_frame(full_rgb, max_side=640)
        lm_data = extract_preview_landmarks(small_rgb)
        self.after(0, self._accept_preview, small_rgb, lm_data)

    def _accept_preview(self, small_rgb, lm_data):
        if not self.local:
            self._cancel_quick(clear=True)
        self.canvas.adjust(0)
        self.session.preview = small_rgb
        self.session.landmarks = lm_data
        self.session.rotation_overridden = False
        self._apply_auto_rotation_if_enabled(force=False)
        self.session.history.clear()
        self.record()
        self._on_tune_preview_changed()

    def _reset_tune_sliders(self):
        spec = self._get_base_preset_spec()
        init_dist = int(round(spec["dist"] * 100))
        init_y = int(round(spec["y"] * 100))
        self.session.rotation_overridden = False
        init_rot = (
            self._compute_auto_rotation_deg(self.session.landmarks)
            if self.chk_auto_level.isChecked()
            else 0
        )

        updates = (
            (self.sld_dist, self.lbl_dist_val, init_dist),
            (self.sld_y, self.lbl_y_val, init_y),
            (self.sld_move_x, self.lbl_move_x_val, 0),
            (self.sld_rot_tune, self.lbl_rot_val, init_rot),
            (self.sld_bright_tune, self.lbl_bright_val, 0),
            (self.sld_contrast_tune, self.lbl_contrast_val, 0),
        )
        for sld, lbl, val in updates:
            sld.blockSignals(True)
            sld.setValue(val)
            sld.blockSignals(False)
            lbl.setText(str(val))
        self.record()
        self._on_tune_preview_changed()

    def _get_base_preset_spec(self, choice_text=None, dpi_val=None):
        choice = (choice_text if choice_text is not None else self.combo.currentText()).strip()
        if dpi_val is None:
            try:
                dpi_val = int(self.dpi_input.text())
            except ValueError:
                dpi_val = 300

        return resolve_preset(choice, dpi_val)

    def _compute_final_crop_params(self, ui_data=None):
        if ui_data is None:
            ui_data = self._read_controls(preview=True)
        return crop_parameters(ui_data)

    def _on_tune_preview_changed(self):
        if self.session.preview is None or _APP_CLOSING.is_set():
            return
        if self.restoring:
            return
        if not self.local:
            if self.ps_render.text().startswith("Đang xem"):
                self.set_status(
                    "Xem nhanh · Nhấn Xem trước bằng Photoshop để kiểm tra trước khi xuất.", "blue"
                )
            self.ps_render.setText("Xem trước bằng Photoshop")
        p = self._compute_final_crop_params()
        info = render_crop_box_preview(
            self.session.preview,
            self.session.landmarks,
            spec=p["spec"],
            final_dist_pc=p["final_dist_pc"],
            final_eye_y_pc=p["final_eye_y_pc"],
            dx_norm=p["final_dx_norm"],
            rot_deg=p["final_rot_deg"] if self.local else -p["final_rot_deg"],
            bright_delta=p["final_bright"],
            contrast_delta=p["final_contrast"],
        )
        self._render_biometrics_ui(info)

    def _render_biometrics_ui(self, info):
        def pix(rgb):
            h, w, _ = rgb.shape
            return QPixmap.fromImage(QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy())

        rgb = self.session.preview
        self.canvas.original = pix(rgb)
        self.canvas.current = self.canvas.original
        p = self._compute_final_crop_params()
        spec = p["spec"]
        c = info["checks"]
        valid = 0 < spec["w"] <= 16000 and 0 < spec["h"] <= 16000
        if valid and c["single_face"]:
            factor = min(1, 640 / max(spec["w"], spec["h"]))
            p["spec"] = {"w": max(1, round(spec["w"] * factor)), "h": max(1, round(spec["h"] * factor))}
            source = Image.fromarray(rgb)
            try:
                if not self.local:
                    # The PS transform negates the UI angle. Match it in the PIL preview.
                    p["final_rot_deg"] = -p["final_rot_deg"]
                crop = render(source, source.size, self.session.landmarks, p, (255, 255, 255))
                if not self.local:
                    crop = self._quick_composite(source, crop, p)
                self.canvas.current = pix(np.array(crop))
            except ValueError:
                valid = False
        if not self.local and not (valid and c["single_face"]):
            self._cancel_quick()
            self.preview_kind.setText("Xem nhanh · Kiểm tra khuôn mặt và khung")
        self.canvas.update()
        ok = valid and all(c.values())
        checks = ["Một khuôn mặt", "Cỡ đầu", "Trong khung", "Góc xoay", "Lệch tâm", "Độ sáng", "Độ nét"]
        failed = [label for label, v in zip(checks, c.values()) if not v]
        summary = (
            "✓  Một khuôn mặt     ✓  Đúng khung"
            if ok
            else "Kiểm tra: " + (", ".join(failed) or "kích thước")
        )
        self.lbl_checklist.setText(summary)
        self.lbl_checklist.setStyleSheet(
            "padding:8px;border-radius:6px;color:#166444;background:#dcf9ec"
            if ok
            else "padding:8px;border-radius:6px;color:#854500;background:#fff1d3"
        )
        self.lbl_checklist.setToolTip(
            f"Đầu {info['head_mm']} mm · Nghiêng {info['tilt_deg']}° · Lệch {info['offset_mm']} mm · Sáng {info['brightness']} · Nét {info['sharpness']}"
        )

    def sync_preset(self, choice):
        spec = self._get_base_preset_spec(choice_text=choice)
        init_dist = int(round(spec["dist"] * 100))
        init_y = int(round(spec["y"] * 100))

        self.sld_dist.blockSignals(True)
        self.sld_y.blockSignals(True)
        self.sld_dist.setValue(init_dist)
        self.sld_y.setValue(init_y)
        self.sld_dist.blockSignals(False)
        self.sld_y.blockSignals(False)
        self.lbl_dist_val.setText(str(init_dist))
        self.lbl_y_val.setText(str(init_y))
        self.session.history.clear()
        self.record()
        self._on_tune_preview_changed()

    def toggle_bg_mode(self, choice):
        self.frame_hex.setVisible(choice == "Tùy chỉnh")

    def toggle_batch_mode(self):
        checked = self.chk_batch.isChecked()
        self.btn_select_batch_dir.setEnabled(checked)
        self.chk_reopen.setEnabled(not checked)
        if checked:
            self._prior_reopen = self.chk_reopen.isChecked()
            self.chk_reopen.setChecked(False)
        else:
            self.chk_reopen.setChecked(getattr(self, "_prior_reopen", True))

    def select_batch_src_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa danh sách ảnh gốc cần xử lý")
        if folder:
            self.batch_src_dir = folder
            self.set_status(f"Đã chọn nguồn: ...{folder[-15:]}", "blue")

    def _read_controls(self, preview=False):
        try:
            dpi = int(self.dpi_input.text())
        except ValueError:
            if not preview:
                raise
            dpi = 300
        return {
            **({} if self.local else {k: v.isChecked() for k, v in self.ps_options.items()}),
            "batch_dir": self.batch_src_dir,
            "choice": self.combo.currentText(),
            "target_dpi": dpi,
            "sld_y": self.sld_y.value(),
            "sld_dist": self.sld_dist.value(),
            "chk_cut": self.chk_cut.isChecked(),
            "bg_mode": self.bg_mode.currentText(),
            "hex_input": self.hex_input.text(),
            "save_dir": self.save_dir,
            "chk_reopen": self.chk_reopen.isChecked(),
            "move_x": self.sld_move_x.value(),
            "rot_tune": self.sld_rot_tune.value(),
            "bright_tune": self.sld_bright_tune.value(),
            "contrast_tune": self.sld_contrast_tune.value(),
            "selected_source_paths": list(self.session.paths),
            "auto_level": self.chk_auto_level.isChecked(),
            "manual_rot_override": self.session.rotation_overridden,
        }

    def run_process(self):
        if self._editing_mask:
            return
        if _APP_CLOSING.is_set():
            return
        if self._running:
            self._request_stop()
            return
        if self._preview_grabbing:
            self.set_status("Đang tải ảnh, vui lòng chờ.", "orange")
            return
        try:
            ui_data = self._read_controls()
        except ValueError:
            QMessageBox.critical(
                self, "Lỗi dữ liệu", "Độ phân giải DPI mục tiêu phải là dạng số nguyên."
            )
            return

        self._start_export(ui_data)

    def _edit_mask(self):
        if self._running or self._preview_grabbing or self._editing_mask:
            return
        if self.chk_batch.isChecked():
            self.set_status("Hãy mở riêng ảnh cần sửa trước khi chạy theo thư mục.", "orange")
            return
        if not self.chk_cut.isChecked():
            self.chk_cut.setChecked(True)
        if not self.local:
            if not self.session.document_id:
                self._pick_preview_images()
                return
            self._ps_preview(edit=True)
            return
        if not self.session.paths:
            self._pick_preview_images()
            return
        self._want_editor = True
        self._schedule_preview()

    def _open_editor(self, key, rgb, alpha, color):
        from photomaster.ui.mask_editor import MaskEditor

        if self._is_closing or self._running:
            return
        edited = self.session.edited_mask(key)
        self._editing_mask = True
        try:
            dlg = MaskEditor(self, rgb, alpha, color, edited)
            if not dlg.exec():
                return
            if not dlg.canvas.a.any():
                self.set_status("Vùng giữ lại trống. Chưa áp dụng thay đổi.", "orange")
                return
            self.session.mask_edit = (
                None if np.array_equal(dlg.canvas.a, dlg.canvas.base) else (key, dlg.canvas.a.copy())
            )
            try:
                self.session.sources.mask(key, Image.fromarray(dlg.canvas.a) if self.session.mask_edit else None, edited=True)
            except OSError:
                self.set_status("Đã giữ nét cọ trong RAM, không ghi được tệp tạm.", "orange")
            self.edit_mask_btn.setText("Sửa vùng chọn ✓" if self.session.mask_edit else "Sửa vùng chọn")
        finally:
            self._editing_mask = False
            if not self.local:
                QTimer.singleShot(0, self._resume_quick)
            if "dlg" in locals():
                dlg.deleteLater()
        if self.local:
            self._schedule_preview()
        else:
            self._ps_preview()

    def _forget_mask(self):
        self.session.mask_edit = None
        self._want_editor = False
        self.edit_mask_btn.setText("Sửa vùng chọn")
