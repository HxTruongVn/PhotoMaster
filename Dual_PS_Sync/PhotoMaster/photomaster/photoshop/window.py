"""Photoshop mode controller and mapping from renderer results to Qt."""

import os
import threading

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QMessageBox,
)

from photomaster.core.image_io import batch_files
from photomaster.diagnostics import _log_error, _show_worker_error
from photomaster.runtime import _APP_CLOSING, _CANCEL_RUN, _stop_requested
from photomaster.ui.window import StudioWindow

from .bridge import PhotoshopBridge, is_modal_error
from .document_sync import DocumentSyncMixin
from .quick_preview import QuickPreviewMixin
from .renderer import PhotoshopRenderer


class PhotoshopWindow(DocumentSyncMixin, QuickPreviewMixin, StudioWindow):
    local = False

    def __init__(self):
        super().__init__()
        self.renderer = PhotoshopRenderer(self.session)
        self._quick_source = 0
        self.session.document_state = None
        self._quick_busy = False
        self._quick_target = self._quick_ready = None
        self._quick_timer = QTimer(self)
        self._quick_timer.setSingleShot(True)
        self._quick_timer.timeout.connect(self._launch_quick)
        for signal in [
            self.chk_cut.toggled,
            self.bg_mode.currentTextChanged,
            self.hex_input.textChanged,
            self.dpi_input.textChanged,
            *(opt.toggled for opt in self.ps_options.values()),
        ]:
            signal.connect(self._ps_controls_changed)
        self.session.proof_cache = None
        self.session.document_id = 0
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        from photomaster.ui.preferences import Preferences

        self.preferences = Preferences(self)
        self._preview_controls = (
            self.canvas,
            self.filename,
            self.combo,
            self.combo.lineEdit(),
            self.dpi_input,
            self.chk_cut,
            self.chk_auto_level,
            self.hex_input,
            *self.sliders,
            *self.bg_mode._buttons.values(),
        )
        for widget in self._preview_controls:
            widget.installEventFilter(self)
        PhotoshopBridge.start_server(
            on_connection_changed=self._on_uxp_connection,
            on_trigger_run=lambda: self.after(0, self._on_f2_pressed),
        )
        self._on_uxp_connection(PhotoshopBridge.is_connected())
        self._start_ps_auto_launcher()
        self._start_ps_lifecycle_watcher()
        self._start_ps_f2_listener()

    def _request_stop(self):
        _CANCEL_RUN.set()
        PhotoshopBridge.abort_current()
        self.set_status("Đang hủy thao tác UXP và trả quyền lại cho Photoshop...", "orange")
        self._set_run_button("⏳ ĐANG DỪNG", "#7f8c8d", False)

    def _finish_stop(self):
        _CANCEL_RUN.clear()
        self.reset_button()
        self.set_status("Đã dừng và trả lại quyền điều khiển cho Photoshop.", "gray")

    def _start_export(self, ui_data):
        if self._blocked_by_ps and not self.chk_batch.isChecked():
            self.load_active_ps_preview()
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Mở PhotoMaster Bridge 3.6.0 trong Photoshop trước khi xuất.", "orange")
            return
        if self.chk_batch.isChecked() or self.session.document_id:
            if not self.ensure_destination():
                return
            ui_data["save_dir"] = self.save_dir
        self._cancel_quick()
        ui_data["expected_id"] = None if self.chk_batch.isChecked() else self.session.document_id
        self._running = True
        _CANCEL_RUN.clear()
        self._sync_mini_button()
        self._set_run_button("⏹ DỪNG", "#c0392b", True)
        if self.chk_batch.isChecked():
            if not self.batch_src_dir or not os.path.exists(self.batch_src_dir):
                QMessageBox.critical(
                    self, "Lỗi thư mục", "Vui lòng chọn thư mục chứa danh sách ảnh gốc."
                )
                self.reset_button()
                return
            self.set_status("Khởi động chế độ hàng loạt...", "purple")
            threading.Thread(target=self._bg_batch_worker, args=(ui_data,), daemon=True).start()
        else:
            self.set_status("Đang kết nối Photoshop (UXP)...", "blue")
            threading.Thread(target=self._bg_worker, args=(ui_data,), daemon=True).start()

    def _ps_editor_ready(self, key, rgb, mask, color):
        self.reset_button()
        if self.session.document_id == key[0]:
            self._open_editor(key, rgb, mask, color)

    def _ps_preview(self, edit=False):
        if self._blocked_by_ps:
            self.load_active_ps_preview()
            return
        if self._running or self._preview_grabbing:
            return
        if not self.session.document_id:
            self.load_active_ps_preview()
            return
        try:
            data = self._read_controls()
        except ValueError:
            self.set_status("Kiểm tra lại DPI.", "orange")
            return
        self._cancel_quick()
        data.update(edit_mask=edit, preview=True, expected_id=self.session.document_id)
        self._running = True
        _CANCEL_RUN.clear()
        self._set_run_button("DỪNG XEM TRƯỚC", "#c0392b", True)
        self.set_status("Photoshop đang dựng bản xem trước…", "blue")
        threading.Thread(target=self._bg_worker, args=(data,), daemon=True).start()

    def _show_ps_render(self, data, image, engine):
        self.reset_button()
        try:
            current = self._read_controls()
        except ValueError:
            return
        if (
            any(data.get(k) != v for k, v in current.items())
            or data["expected_id"] != self.session.document_id
            or data.get("history") != self.session.document_state
        ):
            self.set_status("Ảnh hoặc thông số đã đổi. Nhấn xem trước lại.", "orange")
            return
        self._cancel_quick()
        self.preview_kind.setToolTip("")
        self.preview_kind.setText("Photoshop · " + engine)
        self.canvas.current = QPixmap.fromImage(image)
        self.canvas.update()
        self.ps_render.setText("Đang xem bản PS · Dựng lại")
        self.set_status("Xem trước Photoshop · " + engine, "green")

    def _ps_controls_changed(self, *_):
        if self.session.preview is not None and not self._running:
            self._on_tune_preview_changed()

    def _run_photo_pipeline(self, ps, data, source=None, multi=False):
        result = self.renderer.process(ps, data, source, multi)
        if result.editor is not None or result.preview is not None:
            current = ps.active_info()
            if current.get("id") != data.get("expected_id") or current.get("history") != data.get(
                "history"
            ):
                self.after(0, self.reset_button)
                self.after(0, self.set_status, "Tài liệu đã đổi. Bấm Lấy từ PS để cập nhật.", "orange")
                return result.engine
        if result.editor is not None:
            self.after(0, self._ps_editor_ready, *result.editor)
        elif result.preview is not None:
            rgb = result.preview
            image = QImage(
                rgb.tobytes(), rgb.width, rgb.height, 3 * rgb.width, QImage.Format_RGB888
            ).copy()
            self.after(0, self._show_ps_render, data, image, result.engine)
        elif result.backup:
            self.after(0, self.update_backup_ui, data["source_name"], result.backup)
        return result.engine

    def on_closing(self):
        self.close()

    def closeEvent(self, event):
        if self._running or self._preview_grabbing:
            if self._running and not _CANCEL_RUN.is_set():
                self._request_stop()
            event.ignore()
            QTimer.singleShot(200, self.close)
            return
        self._is_closing = True
        self._cancel_quick(clear=True)
        self.preferences.save()
        event.accept()

    def _bg_batch_worker(self, data):
        self._bg_worker(dict(data, batch=True))

    def _bg_worker(self, data):
        try:
            ps = PhotoshopBridge()
            info = ps.active_info()
            batch = data.get("batch", False)
            if not batch:
                if not info["count"]:
                    self.after(0, self.reset_button)
                    self.after(0, self._pick_preview_images)
                    return
                if (
                    info["id"] != data.get("expected_id")
                    or self.session.preview is None
                    or info.get("history") != self.session.document_state
                ):
                    self.after(0, self.reset_button)
                    self.after(0, self.load_active_ps_preview)
                    return
            data["source_name"] = info["name"]
            data["history"] = info.get("history")
            if data.get("preview"):
                self._run_photo_pipeline(ps, data)
                return
            if batch:
                files = batch_files(data["batch_dir"], photoshop=True)
            else:
                files = [None] + list(data.get("selected_source_paths", []))[1:]
            multi = batch or len(files) > 1
            if not files:
                raise ValueError("Thư mục không có ảnh phù hợp.")
            success = fallback = 0
            for idx, source in enumerate(files, 1):
                if _stop_requested():
                    raise InterruptedError()
                self.after(0, self.set_status, f"Photoshop đang xử lý {idx}/{len(files)}…", "blue")
                try:
                    engine = self._run_photo_pipeline(ps, data, source, multi)
                    fallback += int(engine.startswith("MediaPipe"))
                    success += 1
                except (InterruptedError, TimeoutError, ConnectionError):
                    raise
                except Exception as exc:
                    if not multi or is_modal_error(exc):
                        raise
                    _log_error(f"Bỏ qua {source or info['name']}", exc)
            text = f"Đã xuất {success}/{len(files)}"
            if fallback:
                text += f" · MediaPipe dự phòng {fallback} ảnh"
            if success < len(files):
                text += " · Xem photomaster_errors.log"
            self.after(0, self.reset_button)
            self.after(0, self.set_status, text, "green" if success == len(files) else "orange")
        except InterruptedError:
            if not _stop_requested():
                self.after(0, self._finish_stop)
        except Exception as exc:
            if is_modal_error(exc):
                self.after(0, self.reset_button)
                self.after(0, self.set_status, self._busy_hint + " Sau đó chạy lại.", "orange")
            else:
                _show_worker_error(self, "Lỗi Photoshop", exc)
        finally:
            if _CANCEL_RUN.is_set() and not _APP_CLOSING.is_set():
                self.after(0, self._finish_stop)
