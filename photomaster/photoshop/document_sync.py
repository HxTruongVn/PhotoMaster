"""Foreground-only document checks and explicit selection import."""

import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (
    QFileDialog,
    QMessageBox,
)

from photomaster.core.face_analysis import (
    extract_preview_landmarks,
)
from photomaster.diagnostics import _log_error
from photomaster.runtime import _APP_CLOSING, _stop_requested, data_dir

from .bridge import PhotoshopBridge, is_modal_error
from .windows_host import _find_photoshop_exe, _is_photoshop_running


class DocumentSyncMixin:
    _busy_hint = "Photoshop đang bận · Kết thúc Crop, Transform hoặc hộp thoại rồi bấm Lấy từ PS."
    _needs_check = True
    _passive_read = None
    _blocked_by_ps = False

    _probe_token = None
    _pending_import = False
    _importing = False
    _next_probe = 0.0

    _manual_sync = False
    _event_sync = False

    def _document_changed(self, manual, events):
        if self._is_closing:
            return
        self._manual_sync, self._event_sync = manual, events
        self._needs_check = True
        if manual:
            if self._probe_token:
                self._probe_token.set()
            if self._passive_read and getattr(self, "_silent_check", False) and not self._importing:
                self._passive_read.set()
        elif self._foreground():
            self._next_probe = 0
            self._probe_document()

    def _foreground(self):
        return (
            self.isVisible()
            and self.isActiveWindow()
            and not self.isMinimized()
            and not self.is_mini
            and not self._is_closing
            and not _APP_CLOSING.is_set()
            and QApplication.applicationState() == Qt.ApplicationActive
            and QApplication.activeModalWidget() is None
        )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            self._focus_changed()
            if self.isActiveWindow() and hasattr(self, "_sync_timer"):
                QTimer.singleShot(0, self._resume_foreground)

    def _resume_foreground(self):
        if not self._sync_timer.isActive() and self._foreground():
            self._focus_changed()

    def _focus_changed(self):
        if not hasattr(self, "_sync_timer"):
            return
        if self._foreground():
            self._next_probe = 0
            self._sync_timer.start()
            QTimer.singleShot(120, self._probe_document)
        else:
            self._sync_timer.stop()
            if self._probe_token is not None:
                self._probe_token.set()
            self._needs_check = True
            self._pending_import = False
            if self._passive_read is not None:
                self._passive_read.set()

    def _probe_document(self):
        if (
            self._manual_sync
            or not self._foreground()
            or self._editing_mask
            or self._running
            or self._preview_grabbing
            or self.chk_batch.isChecked()
            or not PhotoshopBridge.is_connected()
            or time.monotonic() < self._next_probe
        ):
            return
        if self._probe_token is not None:
            return
        token = self._probe_token = threading.Event()

        def probe():
            try:
                if self._probe_token is not token:
                    return
                info = PhotoshopBridge().active_info()
                self.after(0, self._probe_ready, token, info, "")
            except Exception as exc:
                self.after(0, self._probe_ready, token, None, str(exc))

        threading.Thread(target=probe, daemon=True).start()

    def _probe_ready(self, token, info, error):
        if self._probe_token is not token:
            return
        self._probe_token = None
        if token.is_set():
            return
        if (
            self._manual_sync
            or not self._foreground()
            or self._editing_mask
            or self._running
            or self._preview_grabbing
            or self.chk_batch.isChecked()
            or not PhotoshopBridge.is_connected()
        ):
            return
        if not info:
            self._next_probe = time.monotonic() + 3
            self.set_status("Chưa đồng bộ · " + error, "orange")
            return
        self._event_sync = bool(info.get("events"))
        self._manual_sync = bool(info.get("manualSync"))
        if self._manual_sync:
            return
        if self._event_sync:
            self._next_probe = time.monotonic() + 12
        if not info["count"]:
            if self.session.document_id:
                self._clear_ps_view()
                self.set_status("Photoshop chưa mở ảnh.", "blue")
            return
        key = (info["id"], info.get("history"))
        if key[1] is None:
            return
        if (
            not self._blocked_by_ps
            and self.session.preview is not None
            and key == (self.session.document_id, self.session.document_state)
        ):
            self._needs_check = False
            return
        self.load_active_ps_preview(check_only_if_changed=True, silent=True, known=info)

    def _import_ps_mask(self):
        if self._running or self._editing_mask or self._importing:
            return
        if self.chk_batch.isChecked():
            self.set_status("Tắt Hàng loạt để nhập vùng chọn của một ảnh.", "orange")
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Hãy kết nối PhotoMaster Bridge.", "orange")
            return
        self._pending_import = True
        if not self._preview_grabbing:
            self.load_active_ps_preview(check_only_if_changed=True)

    def _full_source(self, key):
        """Resolve a native-size source on explicit editing actions only."""
        entry = self.session.sources.get(key)
        if entry or not key[0] or key[1] is None or self.session.preview is None:
            return entry
        from photomaster.ui.automatic_tools import work

        def load():
            from tempfile import TemporaryDirectory
            with TemporaryDirectory(dir=data_dir()) as folder:
                path = Path(folder) / "source.png"
                ps = PhotoshopBridge()
                state = ps.snapshot(path, key[0])
                info = ps.active_info()
                if state != key[1] or (info["id"], info["history"]) != key:
                    raise ValueError("Ảnh đã đổi. Hãy lấy lại từ Photoshop.")
                return self.session.sources.photoshop(key, path)

        self._editing_mask = True
        try:
            result = work(self, "Đang lấy ảnh gốc từ Photoshop…", load)
            if key == self.edit_key():
                return result
        except InterruptedError:
            PhotoshopBridge.abort_current()
        except Exception as exc:
            self.set_status(str(exc), "orange")
        finally:
            self._editing_mask = False

    def _read_pending_mask(self):
        if not self._pending_import:
            return
        self._pending_import = False
        key = (self.session.document_id, self.session.document_state)
        entry = self.session.sources.get(key)
        if not entry or not key[0] or key[1] is None:
            self.set_status("Hãy mở ảnh và chọn vùng trong Photoshop.", "orange")
            return
        self._preview_grabbing = self._importing = True
        self.import_mask_btn.setEnabled(False)
        self.set_status("Đang đọc vùng chọn Photoshop…", "blue")
        token = self._passive_read = threading.Event()

        def worker():
            try:
                from PIL import Image

                with Image.open(entry.path) as im:
                    size = im.size
                ps = PhotoshopBridge()
                if token.is_set():
                    raise InterruptedError()
                mask = ps.selection_mask(key, size)
                if token.is_set():
                    raise InterruptedError()
                info = ps.active_info()
                if key != (info["id"], info.get("history")):
                    raise ValueError("Ảnh vừa thay đổi. Hãy tạo lại mask.")
                self.after(0, self._mask_ready, key, mask, "")
            except Exception as exc:
                self.after(0, self._mask_ready, key, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _mask_ready(self, key, mask, error):
        token = self._passive_read
        self._passive_read = None
        self._preview_grabbing = self._importing = False
        self.import_mask_btn.setEnabled(True)
        if (
            self._is_closing
            or token.is_set()
            or key != (self.session.document_id, self.session.document_state)
        ):
            return
        if mask is None:
            self.set_status(error or "Không đọc được vùng chọn.", "orange")
            return
        self.set_status("Đã đọc vùng chọn PS · Áp dụng các lớp để lưu trong phiên.", "green")
        self._edit_regions(imported=mask)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if getattr(self, "_preview_controls", None) and watched in self._preview_controls:
                self._on_preview_interaction()
        return super().eventFilter(watched, event)

    def toggle_mini_ui(self):
        super().toggle_mini_ui()
        self._focus_changed()
        if not self.is_mini and self.isVisible() and hasattr(self, "_preview_controls"):
            self._needs_check = True
            self._on_preview_interaction()

    def _on_preview_interaction(self):
        if (
            not self._foreground()
            or not self._needs_check
            or self._editing_mask
            or self._running
            or self._preview_grabbing
            or self._is_closing
            or self.chk_batch.isChecked()
            or not PhotoshopBridge.is_connected()
        ):
            return
        self._next_probe = 0
        self._probe_document()

    def _wait_for_ps(self, info, paths):
        self._next_probe = time.monotonic() + 2.5
        target = (info or {}).get("id")
        if target and target != self.session.document_id:
            self._clear_ps_view()
            self.session.document_id = target
            self.filename.setText(info["name"])
        if target and len(paths) > 1:
            self.session.paths = list(paths)
        self._blocked_by_ps = True
        self._needs_check = True
        self.preview_kind.setText(
            "Bản cũ · Đợi Photoshop" if self.session.preview is not None else "Đang chờ Photoshop"
        )
        self.lbl_checklist.show()
        self.lbl_checklist.setText("Hoàn tất thao tác trong PS rồi bấm Lấy từ PS")
        self.lbl_checklist.setStyleSheet("padding:8px;color:#854500;background:#fff1d3")
        self.set_status(self._busy_hint, "orange")

    def _start_ps_auto_launcher(self):
        def _launch():
            time.sleep(1.5)
            if _APP_CLOSING.is_set() or PhotoshopBridge.is_connected() or _is_photoshop_running():
                return
            exe = _find_photoshop_exe()
            if exe:
                try:
                    self.after(0, lambda: self.set_status("Đang tự khởi động Photoshop...", "blue"))
                    subprocess.Popen(
                        [exe],
                        close_fds=True,
                        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                    )
                except Exception as err:
                    _log_error("Tự mở Photoshop lỗi", err)

        threading.Thread(target=_launch, daemon=True).start()

    def _photoshop_exited(self):
        if not self.close_with_ps.isChecked() or self._is_closing:
            return
        if QApplication.activeModalWidget() or self._editing_mask:
            self.set_status("Photoshop đã đóng · Giữ cửa sổ để hoàn tất chỉnh sửa.", "orange")
            return
        self.on_closing()

    def _start_ps_lifecycle_watcher(self):
        def _watch():
            ps_seen = False
            while not _APP_CLOSING.is_set():
                if PhotoshopBridge.is_connected() or _is_photoshop_running():
                    ps_seen = True
                elif ps_seen:
                    time.sleep(1.2)
                    if not PhotoshopBridge.is_connected() and not _is_photoshop_running():
                        self.after(0, self._photoshop_exited)
                        ps_seen = False
                time.sleep(0.6)

        threading.Thread(target=_watch, daemon=True).start()

    def _show_from_photoshop(self):
        if self._is_closing or _APP_CLOSING.is_set():
            return
        target = QApplication.activeModalWidget() or self
        if target.isMinimized():
            target.showNormal()
        target.raise_()
        target.activateWindow()

    def _start_ps_f2_listener(self):
        from .hotkeys import F2Edge, read_action, foreground_allowed

        def _loop():
            edge = F2Edge()
            while not _APP_CLOSING.wait(0.035):
                try:
                    action = read_action(edge)
                    if action and foreground_allowed(True):
                        self.after(0, self._show_from_photoshop if action == "show" else self._on_f2_pressed)
                except Exception as exc:
                    _log_error("Phím tắt Photoshop", exc)
                    _APP_CLOSING.wait(1)

        threading.Thread(target=_loop, daemon=True).start()

    def _on_uxp_connection(self, connected):
        self.after(0, self.update_connection_color, connected)
        label = "●  Photoshop · Đã kết nối" if connected else "●  Chờ Photoshop"
        self.after(0, self.connection.setText, label)
        self.after(0, self.connection.setToolTip, label)
        if _APP_CLOSING.is_set():
            return
        if self._running:
            if not connected:
                self.after(0, self._disconnect_during_job, self._job_token)
            return
        if connected:
            self.after(
                0,
                lambda: self.set_status("Đã kết nối · Đồng bộ khi dùng Photo Master", "green"),
            )
            self.after(0, self._connection_changed, True)
        else:
            self.after(0, self._connection_changed, False)
            self.after(0, lambda: self.set_status("Đang chờ plugin PhotoMaster Bridge...", "orange"))

    def _disconnect_during_job(self, token):
        if self._running and token is self._job_token:
            self._needs_check = True
            self._probe_token = None
            self.session.proof_cache = None
            self.session.caf_patch = None
            self._request_stop()

    def _connection_changed(self, connected):
        self._needs_check = True
        if not connected:
            self._manual_sync = self._event_sync = False
            self._probe_token = None
            self._pending_import = False
            if self._passive_read is not None:
                self._passive_read.set()
            self._clear_ps_view()

    def _clear_ps_view(self):
        self._pending_proof = False
        self._blocked_by_ps = False
        self._needs_check = True
        self._cancel_quick(clear=True)
        self._forget_mask()
        self._native_info = None
        self.session.document_id = 0
        self.session.document_state = None
        self.session.proof_cache = None
        self.session.caf_patch = None
        self.ps_render.setText("Dựng thử")
        self.session.paths = []
        self.session.preview = self.session.landmarks = None
        self.canvas.current = self.canvas.original = None
        self.canvas.update()
        self.filename.setText("Chưa chọn ảnh")
        self.lbl_checklist.hide()
        self.lbl_checklist.setText("Chờ ảnh từ Photoshop")

    def _finish_check(self, cancelled):
        self._preview_grabbing = False
        self._passive_read = None
        self.btn_pick_preview.setEnabled(True)
        self.btn_grab_ps.setEnabled(True)
        if cancelled:
            self._pending_proof = False
            self._pending_import = False
            self._needs_check = True
            if self._foreground():
                self.set_status("Đang chờ đồng bộ tài liệu.", "blue")
        else:
            self._blocked_by_ps = False
            if not self._silent_check:
                self.set_status("Ảnh đang xem đã cập nhật.", "green")
            self._read_pending_mask()
            self._resume_proof()

    def load_active_ps_preview(self, paths=None, check_only_if_changed=False, silent=False, known=None):
        if _APP_CLOSING.is_set() or self._is_closing or self._running or self._preview_grabbing:
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Đang chờ kết nối PhotoMaster Bridge.", "orange")
            return
        self._probe_token = None
        paths = list(paths or [])
        pending_paths = list(self.session.paths) if check_only_if_changed or self._blocked_by_ps else []
        expected = self.session.document_id
        previous = (expected, self.session.document_state)
        edited = bool(
            self.session.automatic
            or self.session.layer_stack
            or self.session.mask_edit
            or any(self.session.region_masks)
        )
        need_full = self._pending_import or edited
        can_reuse = (
            (not self._pending_import or self.session.sources.get(previous) is not None) and
            check_only_if_changed and self.session.preview is not None and not self._blocked_by_ps
        )
        cancelled = threading.Event()
        self._passive_read = cancelled if check_only_if_changed else None
        self._needs_check = False
        self._preview_grabbing = True
        self._silent_check = silent
        if not silent:
            self.btn_pick_preview.setEnabled(False)
            self.btn_grab_ps.setEnabled(False)
            self.set_status(
                "Đang mở ảnh trong Photoshop…" if paths else "Đang kiểm tra ảnh trong PS…", "blue"
            )

        def worker():
            info = None
            dest = data_dir() / ("preview_" + uuid.uuid4().hex + ".png")
            try:
                if cancelled.is_set():
                    self.after(0, self._finish_check, True)
                    return
                ps = PhotoshopBridge()
                info = known or (ps.open_document(paths[0]) if paths else ps.active_info())
                if cancelled.is_set():
                    self.after(0, self._finish_check, True)
                    return
                if not info["count"]:
                    self.after(0, self._finish_ps_view, info, None, [], "")
                    return
                if (
                    can_reuse
                    and info.get("history") is not None
                    and previous == (info["id"], info["history"])
                ):
                    self.after(0, self._finish_check, False)
                    return
                selected = paths or (pending_paths if expected == info["id"] else [])
                key = (info["id"], info.get("history"))
                if info.get("previewRGB") and key[1] is not None and not need_full:
                    small = np.array(ps.thumbnail(dest, key))
                else:
                    state = ps.snapshot(dest, info["id"])
                    if state is not None and state != info.get("history"):
                        self.after(0, self._finish_ps_view, info, None, [], "changed")
                        return
                    if cancelled.is_set():
                        self.after(0, self._finish_check, True)
                        return
                    old = (
                        self.session.sources.get(previous)
                        if edited and previous[0] == key[0] and previous != key
                        else None
                    )
                    entry = self.session.sources.photoshop(key, dest)
                    if old and old.path.exists():
                        from PIL import Image, ImageChops

                        with Image.open(old.path) as a, Image.open(entry.path) as b:
                            info["same_pixels"] = a.size == b.size and all(
                                ImageChops.difference(a.crop(box), b.crop(box)).getbbox() is None
                                for box in (
                                    (0, y, a.width, min(y + 128, a.height)) for y in range(0, a.height, 128)
                                )
                            )
                    small = np.array(entry.rgb(preview=True))
                landmarks = extract_preview_landmarks(small)
                if cancelled.is_set():
                    self.after(0, self._finish_check, True)
                    return
                check = ps.active_info()
                if (
                    check["id"] != info["id"]
                    or check["name"] != info["name"]
                    or info.get("history") != check.get("history")
                ):
                    self.after(0, self._finish_ps_view, check, None, [], "changed")
                    return
                self.after(0, self._finish_ps_view, info, (small, landmarks), selected, "")
            except Exception as exc:
                if not is_modal_error(exc):
                    _log_error("Đồng bộ tài liệu Photoshop", exc)
                self.after(0, self._finish_ps_view, info, None, paths, str(exc))
            finally:
                try:
                    dest.unlink(missing_ok=True)
                except OSError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _finish_ps_view(self, info, payload, paths, error):
        if self._passive_read is not None and self._passive_read.is_set():
            self._finish_check(True)
            return
        if not payload:
            self._pending_proof = False
            self._pending_import = False
            if error:
                self._next_probe = time.monotonic() + 3
                if getattr(self, "_silent_check", False) and not is_modal_error(error):
                    self._finish_check(True)
                    self.set_status("Đồng bộ tạm dừng · " + error, "orange")
                    return
        self._passive_read = None
        self._cancel_quick(clear=True)
        self.session.proof_cache = None
        self.session.caf_patch = None
        self._preview_grabbing = False
        self.btn_pick_preview.setEnabled(True)
        self.btn_grab_ps.setEnabled(True)
        if not payload and is_modal_error(error):
            if paths and info is None:
                self._needs_check = True
                self.set_status(
                    "Photoshop đang bận · Kết thúc thao tác trong PS rồi chọn Mở ảnh lại.", "orange"
                )
            else:
                self._wait_for_ps(info, paths)
            return
        self._blocked_by_ps = False
        if not payload:
            self._needs_check = True
            if info and info.get("id") and error != "changed":
                if self.session.document_id != info["id"]:
                    self._forget_mask()
                self._cancel_quick(clear=True)
                self.session.document_id = info["id"]
                self.session.paths = paths if len(paths) > 1 else []
                self.filename.setText(info["name"])
                self.session.preview = self.session.landmarks = None
                self.canvas.current = self.canvas.original = None
                self.canvas.update()
                self.lbl_checklist.setStyleSheet("padding:8px;color:#854500;background:#fff1d3")
                self.lbl_checklist.show()
                self.lbl_checklist.setText("Chưa có bản xem trước")
                self.set_status("Đã mở trong PS · Lỗi xem trước: " + error, "orange")
                return
            if error and error != "changed" and self.session.document_id:
                self.set_status("Không mở được tệp · " + error, "red")
                return
            self._clear_ps_view()
            if error == "changed":
                self.set_status("Ảnh trong PS vừa thay đổi · Bấm Lấy từ PS để cập nhật.", "orange")
            else:
                self.set_status(
                    error or "Photoshop chưa mở ảnh · Chọn Mở ảnh", "red" if error else "blue"
                )
            return
        if info.get("same_pixels") and self.session.document_id == info["id"]:
            self.rekey_edits((info["id"], info["history"]))
        elif (
            self.session.document_id != info["id"]
            or self.session.document_state != info.get("history")
            or (self.session.mask_edit and self.session.mask_edit[0][1] != info.get("history"))
        ):
            self._forget_mask()
        self.session.document_id = info["id"]
        self.session.paths = paths if len(paths) > 1 else []
        self.session.document_state = info.get("history")
        self._native_info = (self.edit_key(), info.get("width"), info.get("height"))
        if info.get("same_pixels") and self.session.preview is not None:
            self._on_tune_preview_changed()
        else:
            self._accept_preview(*payload)
        self.filename.setText(info["name"] + (f" · 1/{len(paths)}" if len(paths) > 1 else ""))
        self.set_status("Đã lấy từ Photoshop · " + info["name"], "green")

        self._read_pending_mask()
        self._resume_proof()

    def _pick_preview_images(self):
        if self._editing_mask or self._running or self._preview_grabbing:
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Kết nối PhotoMaster Bridge trước khi mở ảnh.", "orange")
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Mở trong Photoshop",
            "",
            "Ảnh (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.psd *.psb)",
        )
        if paths:
            self.chk_batch.setChecked(False)
            self.load_active_ps_preview(paths=[str(Path(p).resolve()) for p in paths])

    def reopen_backup_file(self, index):
        if self._running or not self.btn.isEnabled() or _stop_requested():
            return
        target_path = self.combo_backup.itemData(index)
        if not target_path:
            return
        if not os.path.exists(target_path):
            QMessageBox.critical(self, "Lỗi", "Bản sao ảnh gốc tạm thời không còn tồn tại.")
            return
        self.set_status("Đang nạp lại ảnh gốc...", "blue")

        self.load_active_ps_preview(paths=[target_path])

    def update_backup_ui(self, display_name, backup_path):
        existing = {self.combo_backup.itemText(i) for i in range(self.combo_backup.count())}
        label, n = display_name, 2
        while label in existing:
            label = f"{display_name} ({n})"
            n += 1
        self.combo_backup.addItem(label, str(backup_path))
        self.combo_backup.setCurrentIndex(self.combo_backup.count() - 1)
