"""Photoshop mode controller and mapping from renderer results to Qt."""

import os
import threading
import traceback

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
)

from photomaster.core.image_io import batch_files
from photomaster.diagnostics import _log_error, _show_worker_error
from photomaster.runtime import _CANCEL_RUN, _stop_requested, _JOB, _ABANDONED
from photomaster.ui.window import StudioWindow

from .bridge import PhotoshopBridge, is_modal_error
from .document_sync import DocumentSyncMixin
from .quick_preview import QuickPreviewMixin
from .renderer import PhotoshopRenderer


class PhotoshopWindow(DocumentSyncMixin, QuickPreviewMixin, StudioWindow):
    local = False

    def __init__(self):
        self._pending_proof = False
        self._job_token = None
        self._worker_thread = None
        self._close_pending = False
        self._close_ready = False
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
            on_document_changed=lambda manual, events: self.after(0, self._document_changed, manual, events),
            on_show_app=lambda: self.after(0, self._show_from_photoshop),
        )
        self._on_uxp_connection(PhotoshopBridge.is_connected())
        self._start_ps_auto_launcher()
        self._start_ps_lifecycle_watcher()
        self._start_ps_f2_listener()
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(750)
        self._sync_timer.timeout.connect(self._probe_document)
        self._focus_changed()

    STOP_MS = 1500
    PROOF_MS = 45000

    def _proof_timeout(self, token):
        if token is self._job_token and self._running and not token.is_set():
            _log_error("Dựng thử", "Hết thời gian chờ dựng ảnh")
            self._request_stop()
            self.set_status("Hết thời gian xem trước · Đang hủy yêu cầu.", "orange")

    def _proof_error(self, reason):
        self.reset_button()
        self.session.proof_cache = None
        self.ps_render.setText("Dựng thử")
        self.preview_kind.setText("Chưa dựng được bản PS · Giữ ảnh đang xem")
        self.preview_kind.setToolTip(reason)
        self.set_status("Dựng thử · " + reason[:165], "red")
        self.status.setToolTip(reason)

    def _resume_proof(self):
        pending, self._pending_proof = self._pending_proof, False
        if pending and not self._is_closing and not self._close_pending and not self._editing_mask:
            self._ps_preview()

    def after(self, milliseconds, callback, *args):
        # A queued result can arrive after Stop or after a new document was opened.
        token = getattr(_JOB, "cancel", None)
        if token is None:
            return super().after(milliseconds, callback, *args)

        def deliver():
            if token is self._job_token and not token.is_set() and not self._is_closing:
                callback(*args)

        super().after(milliseconds, deliver)

    def _launch_job(self, data, batch=False):
        token = self._job_token = threading.Event()

        def work():
            _JOB.cancel = token
            try:
                self._bg_worker(dict(data, batch=True) if batch else data)
            finally:
                del _JOB.cancel
                self.after(0, self._job_ended, token)

        self._worker_thread = threading.Thread(target=work, daemon=True)
        try:
            self._worker_thread.start()
            if data.get("preview"):
                QTimer.singleShot(self.PROOF_MS, self, lambda: self._proof_timeout(token))
        except RuntimeError as exc:
            self.reset_button()
            self.set_status(str(exc), "red")

    def _job_ended(self, token):
        if token is not self._job_token:
            return
        self._job_token = None
        if self._running:
            self.reset_button()
        if token.is_set():
            message = (
                "Đã dừng chờ Photoshop. Kiểm tra ảnh trước khi xuất lại."
                if PhotoshopBridge.is_connected()
                else "Đã ngắt tác vụ · Chờ Photoshop kết nối lại."
            )
            self.set_status(message, "orange")
        if self._close_pending:
            self.close()

    def _request_stop(self):
        if not self._running:
            return
        token = self._job_token
        if token is None:
            self.reset_button()
            return
        if token.is_set():
            return
        token.set()
        _CANCEL_RUN.set()
        self.set_status("Đang hủy thao tác Photoshop…", "orange")
        self._set_run_button("⏳ ĐANG DỪNG", "#7f8c8d", False)
        QTimer.singleShot(self.STOP_MS, lambda: self._job_ended(token))
        PhotoshopBridge.abort_current()

    def _cleanup_busy(self):
        if self._close_pending:
            return True
        if self._worker_thread and self._worker_thread.is_alive() and not self._running:
            self.set_status(
                "Tác vụ trước đang dọn dẹp. Có thể chỉnh ảnh hoặc đóng cửa sổ.", "orange"
            )
            return True
        return False

    def _start_export(self, ui_data):
        if self._cleanup_busy():
            return
        if self._blocked_by_ps and not self.chk_batch.isChecked():
            self.load_active_ps_preview()
            return
        if not PhotoshopBridge.is_connected():
            self.set_status(
                "Hãy mở PhotoMaster Bridge 4.3.5 trong Photoshop trước khi xuất.", "orange"
            )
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
            self._launch_job(ui_data, batch=True)
        else:
            self.set_status("Đang kết nối Photoshop (UXP)...", "blue")
            self._launch_job(ui_data)

    def _edit_in_ps(self):
        if self.chk_batch.isChecked() or not self.session.document_id or self.session.preview is None:
            self.set_status("Mở một ảnh và tắt Hàng loạt trước khi sửa mask.", "orange")
            return
        if not self._preview_grabbing and not self._running:
            self.chk_cut.setChecked(True)
            self._ps_preview(edit="photoshop")

    def _ps_editor_ready(self, key, rgb, mask, color, mode=True):
        self.reset_button()
        if self.edit_key() != key:
            return
        if mode == "photoshop":
            from .mask_exchange import exchange_mask

            exchange_mask(self, key, mask)
        else:
            self._open_editor(key, rgb, mask, color)

    def _ps_preview(self, edit=False):
        if self._cleanup_busy():
            return
        if self._running or self._editing_mask or self._is_closing:
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Chưa kết nối · Mở PhotoMaster Bridge trong Photoshop.", "orange")
            return
        if (
            self._preview_grabbing
            or self._blocked_by_ps
            or not self.session.document_id
            or self.session.preview is None
        ):
            if self._importing or self._pending_import:
                self.set_status("Đang đọc vùng chọn. Bấm xem lại sau khi hoàn tất.", "orange")
                return
            self._pending_proof = not edit
            if not self._preview_grabbing:
                self.load_active_ps_preview()
            else:
                self.set_status("Đang lấy ảnh · Sẽ dựng bản PS khi tải xong.", "blue")
            return
        try:
            data = self._read_controls()
        except ValueError:
            self.set_status("Kiểm tra lại DPI.", "orange")
            return
        self._probe_token = None
        self._cancel_quick()
        data.update(edit_mask=edit, preview=True, expected_id=self.session.document_id)
        self._running = True
        _CANCEL_RUN.clear()
        self._set_run_button("DỪNG XEM TRƯỚC", "#c0392b", True)
        self.set_status("Photoshop đang dựng bản xem trước…", "blue")
        self._launch_job(data)

    def _show_ps_render(self, data, image, engine, patch=None):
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
        self.session.caf_patch = patch
        self.preview_kind.setText("Photoshop · " + engine + (" · Đã bù CAF" if patch else ""))
        self.canvas.current = QPixmap.fromImage(image)
        self.canvas.update()
        self.ps_render.setText("Đang xem PS ↻")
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
                self.after(
                    0, self.set_status, "Tài liệu đã đổi. Bấm Lấy từ PS để cập nhật.", "orange"
                )
                return result.engine
        if result.editor is not None:
            self.after(0, self._ps_editor_ready, *result.editor, data.get("edit_mask"))
        elif result.preview is not None:
            rgb = result.preview
            image = QImage(
                rgb.tobytes(), rgb.width, rgb.height, 3 * rgb.width, QImage.Format_RGB888
            ).copy()
            self.after(0, self._show_ps_render, data, image, result.engine, result.caf_patch)
        elif result.backup:
            self.after(0, self.update_backup_ui, data["source_name"], result.backup)
        if data.get("_regions"):
            data["_regions"].record(output=result.jpeg)
        return result.engine

    def on_closing(self):
        self.close()

    def _close_deadline(self):
        if self._close_pending and not self._is_closing:
            self._close_ready = True
            self.close()

    def closeEvent(self, event):
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            from .hotkeys import skip_listener

            skip_listener()
        if not self._close_ready and (self._running or self._preview_grabbing):
            event.ignore()
            if not self._close_pending:
                self._close_pending = True
                self._sync_timer.stop()
                QTimer.singleShot(self.STOP_MS, self._close_deadline)
                if self._running:
                    self._request_stop()
                else:
                    _CANCEL_RUN.set()
                    PhotoshopBridge.abort_current()
            return
        if self._preview_grabbing or (self._worker_thread and self._worker_thread.is_alive()):
            _ABANDONED.set()
        self._is_closing = True
        self._sync_timer.stop()
        self._cancel_quick(clear=True)
        try:
            self.preferences.save()
        except Exception as exc:
            _log_error("Lưu tùy chọn khi đóng", exc)
        event.accept()

    def _bg_worker(self, data):
        report = None
        try:
            ps = PhotoshopBridge()
            info = ps.active_info()
            batch = data.get("batch", False)
            if not batch:
                if not info["count"]:
                    self.after(0, self.reset_button)
                    if data.get("preview"):
                        self.after(0, self._clear_ps_view)
                        self.after(0, self.set_status, "Photoshop chưa mở ảnh.", "orange")
                    else:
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
            if data.get("edit_mask") == "photoshop" and not info.get("maskExchange"):
                raise ValueError("Cập nhật PhotoMaster Bridge R3 để sửa mask trong Photoshop.")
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
            if batch and data.get("auto_regions"):
                from photomaster.core.batch_regions import begin_batch

                self.after(
                    0, self.set_status, "Chuẩn bị phân vùng · Lần đầu tải khoảng 16 MB…", "blue"
                )
                report = data["_regions"] = begin_batch(data)
                report.total = len(files)
            success = fallback = 0
            for idx, source in enumerate(files, 1):
                if _stop_requested():
                    raise InterruptedError()
                self.after(0, self.set_status, f"Photoshop đang xử lý {idx}/{len(files)}…", "blue")
                try:
                    if report:
                        report.start(idx, source)
                    engine = self._run_photo_pipeline(ps, data, source, multi)
                    fallback += int(engine.startswith("MediaPipe"))
                    success += 1
                except (InterruptedError, TimeoutError, ConnectionError):
                    raise
                except Exception as exc:
                    if not multi or is_modal_error(exc):
                        raise
                    if report:
                        report.record(str(exc) or type(exc).__name__)
                    _log_error(f"Bỏ qua {source or info['name']}", exc)
            text = f"Đã xuất {success}/{len(files)}"
            if fallback:
                text += f" · MediaPipe dự phòng {fallback} ảnh"
            if success < len(files):
                text += " · Xem photomaster_errors.log"
            self.after(0, self.reset_button)
            self.after(0, self.set_status, text, "green" if success == len(files) else "orange")
        except InterruptedError:
            self.after(0, self.reset_button)
            self.after(0, self.set_status, "Thao tác đã dừng.", "orange")
        except Exception as exc:
            if data.get("preview") and not _stop_requested():
                _log_error(
                    "Dựng thử",
                    f"CAF={data.get('caf')} cut={data.get('chk_cut')} · {traceback.format_exc()}",
                )
            if not PhotoshopBridge.is_connected() or isinstance(exc, ConnectionError):
                self.after(0, self.reset_button)
                self.after(
                    0, self.set_status, "Mất kết nối · Kiểm tra Photoshop và Bridge.", "orange"
                )
            elif is_modal_error(exc):
                self.after(0, self.reset_button)
                self.after(0, self.set_status, self._busy_hint + " Sau đó chạy lại.", "orange")
            elif data.get("preview"):
                self.after(0, self._proof_error, str(exc) or type(exc).__name__)
            else:
                _show_worker_error(self, "Lỗi Photoshop", exc)
        finally:
            if report:
                self.after(0, self.batch_finished, report)
