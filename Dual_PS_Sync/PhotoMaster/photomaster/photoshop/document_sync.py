"""Synchronize active Photoshop tabs, source snapshots and the F2 shortcut."""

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
from PySide6.QtCore import QTimer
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
from .websocket_server import _UxpWsServer
from .windows_host import _find_photoshop_exe, _is_photoshop_running


class DocumentSyncMixin:
    _retry_at = None
    _retry_delay = 0.75
    _retry_paths = ()
    _busy_hint = "Photoshop đang bận · Hoàn tất hoặc hủy Crop, Transform hay hộp thoại trong PS."

    def _reset_retry(self):
        self._retry_at = None
        self._retry_delay = 0.75
        self._retry_paths = ()

    def _wait_for_ps(self, info, paths):
        # Only repeat a read. Replaying an open or export could modify another document.
        target = (info or {}).get("id")
        if target and target != self.session.document_id:
            self._clear_ps_view()
            self.session.document_id = target
            self.filename.setText(info["name"])
        if target and len(paths) > 1:
            self.session.paths = list(paths)
        self._retry_paths = tuple(self.session.paths)
        self._retry_at = time.monotonic() + self._retry_delay
        self._retry_delay = min(3.0, self._retry_delay * 2)
        self.preview_kind.setText(
            "Bản cũ · Đợi Photoshop" if self.session.preview is not None else "Đang chờ Photoshop"
        )
        self.lbl_checklist.setText("Hoàn tất thao tác trong PS để cập nhật ảnh")
        self.lbl_checklist.setStyleSheet("padding:8px;color:#854500;background:#fff1d3")
        self.set_status("Chờ Photoshop · Kết thúc thao tác trong PS, ảnh sẽ tự cập nhật.", "orange")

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
                0, lambda: self.set_status("Đã kết nối Photoshop (UXP) — Nhấn F2 để chạy", "green")
            )
            if not self.session.paths:
                self.after(0, lambda: self.load_active_ps_preview(silent=True))
        else:
            self.after(0, lambda: self.set_status("Đang chờ plugin PhotoMaster Bridge...", "orange"))

    def _clear_ps_view(self):
        self._reset_retry()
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

    def _follow_ps(self):
        if (
            self._editing_mask
            or self._running
            or self._preview_grabbing
            or _stop_requested()
            or self.chk_batch.isChecked()
        ):
            return
        server = _UxpWsServer.get()
        if not server.is_connected():
            self._reset_retry()
            self._last_notice = None
            self.session.proof_cache = None
            if self.session.document_id:
                self._clear_ps_view()
            return
        notice = server.active_notice
        if notice is None or notice is self._last_notice:
            if self._retry_at is not None and time.monotonic() >= self._retry_at:
                self.load_active_ps_preview(silent=True, retry=True)
            return
        self._last_notice = notice
        doc_id, name = notice[:2]
        if not doc_id:
            self._clear_ps_view()
            self.set_status("Photoshop chưa mở ảnh · Chọn Mở ảnh", "blue")
        elif doc_id != self.session.document_id or (
            len(notice) > 2 and notice[2] is not None and notice[2] != self.session.document_state
        ):
            self.load_active_ps_preview(silent=True)
        elif not self.session.paths:
            self.filename.setText(name)

    def load_active_ps_preview(self, silent=False, paths=None, retry=False):
        if _APP_CLOSING.is_set() or self._running or self._preview_grabbing:
            return
        if not PhotoshopBridge.is_connected() and not paths:
            if not silent:
                self.set_status("Đang chờ kết nối PhotoMaster Bridge.", "orange")
            return
        pending_paths = self._retry_paths
        expected = self.session.document_id
        if not retry:
            self._reset_retry()
        paths = list(paths or [])
        self.session.proof_cache = None
        self._cancel_quick()
        self._preview_grabbing = True
        self._notice_at_start = _UxpWsServer.get().active_notice
        self.btn_pick_preview.setEnabled(False)
        self.btn_grab_ps.setEnabled(False)
        if not retry:
            self.set_status(
                "Đang mở ảnh trong Photoshop…" if paths else "Đang lấy ảnh từ Photoshop…", "blue"
            )

        def worker():
            info = None
            dest = data_dir() / ("preview_" + uuid.uuid4().hex + ".png")
            try:
                ps = PhotoshopBridge()
                info = ps.open_document(paths[0]) if paths else ps.active_info()
                if not info["count"]:
                    self.after(0, self._finish_ps_view, info, None, [], "")
                    return
                selected = paths or (list(pending_paths) if expected == info["id"] else [])
                state = ps.snapshot(dest, info["id"])
                if state is not None and state != info.get("history"):
                    self.after(0, self._finish_ps_view, info, None, [], "changed")
                    return
                key = (info["id"], info.get("history"))
                entry = self.session.sources.photoshop(key, dest)
                small = np.array(entry.rgb(preview=True))
                landmarks = extract_preview_landmarks(small)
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
        self._preview_grabbing = False
        self.btn_pick_preview.setEnabled(True)
        self.btn_grab_ps.setEnabled(True)
        if not payload and is_modal_error(error):
            self._last_notice = getattr(self, "_notice_at_start", None)
            if paths and info is None:
                self._reset_retry()
                self.set_status(
                    "Photoshop đang bận · Kết thúc thao tác trong PS rồi chọn Mở ảnh lại.", "orange"
                )
            else:
                self._wait_for_ps(info, paths)
            return
        self._reset_retry()
        if not payload:
            self._last_notice = getattr(self, "_notice_at_start", None)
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
                QTimer.singleShot(160, lambda: self.load_active_ps_preview(True))
            else:
                self.set_status(
                    error or "Photoshop chưa mở ảnh · Chọn Mở ảnh", "red" if error else "blue"
                )
            return
        self._last_notice = getattr(self, "_notice_at_start", None)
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
            self.set_status("Kết nối PhotoMaster Bridge 3.2 trước khi mở ảnh.", "orange")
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
