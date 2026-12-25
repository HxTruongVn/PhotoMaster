"""Read Photoshop documents on user input only. No tab polling or timed retries."""

import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

import numpy as np
import win32api
import win32con
import win32gui
from PySide6.QtCore import QEvent, Qt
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

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow():
            self._needs_check = True
            if self._passive_read is not None:
                self._passive_read.set()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if getattr(self, "_preview_controls", None) and watched in self._preview_controls:
                self._on_preview_interaction()
        return super().eventFilter(watched, event)

    def toggle_mini_ui(self):
        super().toggle_mini_ui()
        # Restoring a startup preference is not a user action.
        if not self.is_mini and self.isVisible() and hasattr(self, "_preview_controls"):
            self._needs_check = True
            self._on_preview_interaction()

    def _on_preview_interaction(self):
        if (
            not self._needs_check
            or self._editing_mask
            or self._running
            or self._preview_grabbing
            or self._is_closing
            or self.chk_batch.isChecked()
            or not PhotoshopBridge.is_connected()
        ):
            return
        self.load_active_ps_preview(check_only_if_changed=True)

    def _wait_for_ps(self, info, paths):
        # No scheduled retries: a new interaction is required.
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

    def _start_ps_lifecycle_watcher(self):
        def _watch():
            ps_seen = False
            while not _APP_CLOSING.is_set():
                if PhotoshopBridge.is_connected() or _is_photoshop_running():
                    ps_seen = True
                elif ps_seen:
                    time.sleep(1.2)
                    if not PhotoshopBridge.is_connected() and not _is_photoshop_running():
                        self.after(0, self.on_closing)
                        return
                time.sleep(0.6)

        threading.Thread(target=_watch, daemon=True).start()

    def _start_ps_f2_listener(self):
        def _loop():
            was_pressed = False
            while not _APP_CLOSING.is_set():
                try:
                    pressed = (win32api.GetAsyncKeyState(win32con.VK_F2) & 0x8000) != 0
                    if pressed and not was_pressed:
                        fg = win32gui.GetForegroundWindow()
                        title = win32gui.GetWindowText(fg).lower() if fg else ""
                        cls = win32gui.GetClassName(fg).lower() if fg else ""
                        is_ps = (
                            "adobe photoshop" in title
                            or cls in ("photoshop", "owl.applicationframe")
                            or title == "photo master"
                        )
                        if is_ps:
                            self.after(0, self._on_f2_pressed)
                    was_pressed = pressed
                except Exception:
                    pass
                time.sleep(0.05)

        threading.Thread(target=_loop, daemon=True).start()

    def _on_uxp_connection(self, connected):
        self.after(0, self.connection.setStyleSheet, "color:#0a8544" if connected else "color:#99520c")
        self.after(
            0, self.connection.setText, "●  Photoshop · Đã kết nối" if connected else "●  Chờ Photoshop"
        )
        if _APP_CLOSING.is_set() or self._running:
            return
        if connected:
            self.after(
                0,
                lambda: self.set_status("Đã kết nối · Bấm vào khung ảnh hoặc Lấy từ PS để xem", "green"),
            )
            self.after(0, self._connection_changed, True)
        else:
            self.after(0, self._connection_changed, False)
            self.after(0, lambda: self.set_status("Đang chờ plugin PhotoMaster Bridge...", "orange"))

    def _connection_changed(self, connected):
        self._needs_check = True
        if not connected:
            if self._passive_read is not None:
                self._passive_read.set()
            self._clear_ps_view()

    def _clear_ps_view(self):
        self._blocked_by_ps = False
        self._needs_check = True
        self._cancel_quick(clear=True)
        self._forget_mask()
        self.session.document_id = 0
        self.session.document_state = None
        self.session.proof_cache = None
        self.ps_render.setText("Xem trước bằng Photoshop")
        self.session.paths = []
        self.session.preview = self.session.landmarks = None
        self.canvas.current = self.canvas.original = None
        self.canvas.update()
        self.filename.setText("Chưa chọn ảnh")
        self.lbl_checklist.setText("Chờ ảnh từ Photoshop")

    def _finish_check(self, cancelled):
        self._preview_grabbing = False
        self._passive_read = None
        self.btn_pick_preview.setEnabled(True)
        self.btn_grab_ps.setEnabled(True)
        if cancelled:
            self._needs_check = True
            self.set_status("Bấm vào khung ảnh để kiểm tra lại tài liệu.", "blue")
        else:
            self._blocked_by_ps = False
            self.set_status("Ảnh đang xem đã cập nhật.", "green")

    def load_active_ps_preview(self, paths=None, check_only_if_changed=False):
        if _APP_CLOSING.is_set() or self._is_closing or self._running or self._preview_grabbing:
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Đang chờ kết nối PhotoMaster Bridge.", "orange")
            return
        paths = list(paths or [])
        pending_paths = list(self.session.paths) if check_only_if_changed or self._blocked_by_ps else []
        expected = self.session.document_id
        previous = (expected, self.session.document_state)
        can_reuse = (
            check_only_if_changed and self.session.preview is not None and not self._blocked_by_ps
        )
        cancelled = threading.Event()
        self._passive_read = cancelled if check_only_if_changed else None
        self._needs_check = False
        self._preview_grabbing = True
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
                info = ps.open_document(paths[0]) if paths else ps.active_info()
                if not info["count"]:
                    self.after(0, self._finish_ps_view, info, None, [], "")
                    return
                if cancelled.is_set():
                    self.after(0, self._finish_check, True)
                    return
                if (
                    can_reuse
                    and info.get("history") is not None
                    and previous == (info["id"], info["history"])
                ):
                    self.after(0, self._finish_check, False)
                    return
                selected = paths or (pending_paths if expected == info["id"] else [])
                state = ps.snapshot(dest, info["id"])
                if state is not None and state != info.get("history"):
                    self.after(0, self._finish_ps_view, info, None, [], "changed")
                    return
                key = (info["id"], info.get("history"))
                entry = self.session.sources.photoshop(key, dest)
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
        self._passive_read = None
        self._cancel_quick(clear=True)
        self.session.proof_cache = None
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
        if self.session.document_id != info["id"] or (
            self.session.mask_edit and self.session.mask_edit[0][1] != info.get("history")
        ):
            self._forget_mask()
        self.session.document_id = info["id"]
        self.session.paths = paths if len(paths) > 1 else []
        self.session.document_state = info.get("history")
        self._accept_preview(*payload)
        self.filename.setText(info["name"] + (f" · 1/{len(paths)}" if len(paths) > 1 else ""))
        self.set_status("Đã lấy từ Photoshop · " + info["name"], "green")

    def _pick_preview_images(self):
        if self._editing_mask or self._running or self._preview_grabbing:
            return
        if not PhotoshopBridge.is_connected():
            self.set_status("Kết nối PhotoMaster Bridge 3.6 trước khi mở ảnh.", "orange")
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
