"""Standalone file selection, asynchronous preview and batch export."""

import threading
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMessageBox,
)

from photomaster.core.framing import background_color
from photomaster.core.image_io import batch_files, save_jpeg
from photomaster.core.validation import validate_output
from photomaster.diagnostics import _log_error
from photomaster.runtime import _CANCEL_RUN, _stop_requested
from photomaster.ui.window import StudioWindow

from .renderer import StandaloneRenderer


class StandaloneWindow(StudioWindow):
    local = True

    def __init__(self):
        super().__init__()
        self.renderer = StandaloneRenderer(self.session)
        from PySide6.QtGui import QKeySequence, QShortcut

        self.shortcut = QShortcut(QKeySequence("F2"), self)
        self.shortcut.activated.connect(self._on_f2_pressed)
        self.drive_combo.setText(self.save_dir)
        self.set_status("Độc lập · Kéo để căn ảnh, lăn chuột để đổi tỉ lệ mặt.", "blue")

        self._generation = 0
        self._busy_preview = False
        self._queued_preview = False

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._launch_preview)
        for sig in (
            self.chk_cut.toggled,
            self.bg_mode.currentTextChanged,
            self.hex_input.textChanged,
            self.cut_engine.currentIndexChanged,
            self.studio_edges.toggled,
        ):
            sig.connect(self._schedule_preview)
        self.dpi_input.textChanged.connect(self._schedule_preview)
        from photomaster.ui.preferences import Preferences

        self.preferences = Preferences(self)

    def _schedule_preview(self, *_):
        if not hasattr(self, "_preview_timer"):
            return
        self._generation += 1
        self.ps_render.setText("Dựng thử")
        self._queued_preview = False
        self._preview_timer.stop()
        if not self.session.paths or self._running or self._is_closing:
            return
        if not self.chk_cut.isChecked() and not self.caf_enabled.isChecked():
            self._want_editor = False
            self._show_plain()
            self.set_status("Ảnh gốc · Đã tắt tách nền", "gray")
            return
        if not self.chk_cut.isChecked():
            self._want_editor = False
            self._show_plain()
            self.set_status("Đang kiểm tra vùng thiếu…", "blue")
        else:
            self.set_status("Đang cập nhật nền ảnh đầu tiên…", "blue")
        self._preview_timer.start(180)

    def _local_draft(self, source, crop, params):
        """Reuse the last source matte during a drag, before the worker settles."""
        from photomaster.caf.core import portrait
        from photomaster.core.framing import transform_frame

        alpha = None
        data = dict(preview=True, caf=True, chk_cut=self.chk_cut.isChecked())
        if data["chk_cut"]:
            cached = self.renderer.draft_mask
            if cached is None:
                return crop
            identity, edit, layers, engine, repair, mask = cached
            if (
                identity != self.session.local_identity
                or edit is not self.session.mask_edit
                or layers is not self.session.layer_preview
                or engine != self.cut_engine.currentData()
                or repair != self.repair.isChecked()
            ):
                return crop
            alpha = transform_frame(mask, source.size, self.session.landmarks, params, 0)
            color = background_color(self._read_controls(preview=True))
            crop = Image.composite(crop, Image.new("RGB", crop.size, color), alpha)
        return portrait(
            source, source.size, self.session.landmarks, params, crop, data, lambda: False, alpha
        )

    def _show_plain(self):
        if self.session.preview is not None:
            super()._on_tune_preview_changed()

    def _on_tune_preview_changed(self, *_):
        if self.restoring:
            return
        if self.chk_cut.isChecked():
            self._show_plain()
        self._schedule_preview()

    def _launch_preview(self):
        if self._running or self._is_closing or not self.session.paths:
            return
        if self._busy_preview:
            self._queued_preview = True
            return
        gen = self._generation
        path = self.session.paths[0]
        try:
            data = self._read_controls()
            data.update(
                preview=True,
                cut_engine=self.cut_engine.currentData(),
                studio=self.studio_edges.isChecked(),
            )
            color = background_color(data)
        except ValueError as e:
            self._want_editor = False
            self._show_plain()
            self.set_status(f"Chưa thay nền · {e}", "orange")
            return
        self._busy_preview = True

        def work():
            result = None
            error = ""
            try:
                out, _ = self.renderer.process(
                    path,
                    data,
                    color,
                    lambda: self._generation != gen or self._is_closing or _stop_requested(),
                )
                out.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
                result = np.array(out)
            except InterruptedError:
                pass
            except Exception as exc:
                error = str(exc)
            finally:
                self.after(0, self._finish_preview, gen, result, error, data.get("_has_gap", False))

        threading.Thread(target=work, daemon=True).start()

    def _finish_preview(self, gen, result, error, gap=False):
        self._busy_preview = False
        if self._is_closing or self._running:
            return
        if gen == self._generation:
            if result is not None:
                h, w, _ = result.shape
                self.canvas.current = QPixmap.fromImage(
                    QImage(result.data, w, h, w * 3, QImage.Format_RGB888).copy()
                )
                self.canvas.update()
                count = len(self.session.paths)
                label = "Xem nhanh · Màu cam là vùng cần bù" if gap else "Xem nhanh"
                self.set_status(f"{label} · Ảnh 1/{count} · Giữ So sánh để xem gốc", "green")

                if self._want_editor and self.renderer.cache:
                    cache_key, src, mask, _, _ = self.renderer.cache
                    if mask is not None:
                        self._want_editor = False
                        self._open_editor(
                            cache_key[0],
                            np.asarray(src),
                            np.asarray(mask),
                            background_color(self._read_controls()),
                        )
            elif error:
                self._want_editor = False
                self._show_plain()
                self.set_status(
                    ("Chưa tách nền · " if self.chk_cut.isChecked() else "CAF · ") + error, "orange"
                )
        if self._queued_preview:
            self._queued_preview = False
            self._preview_timer.start(1)

    def _compute_auto_rotation_deg(self, lm_data):
        return -super()._compute_auto_rotation_deg(lm_data)

    def _pick_preview_images(self):
        if self._running or not self.btn_pick_preview.isEnabled():
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Chọn ảnh", "", "Ảnh (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff)"
        )
        if not paths:
            return
        self._load_paths(paths)

    def _load_paths(self, paths):
        self.renderer.proof = None
        self._forget_mask()
        self.session.paths = []
        self._schedule_preview()
        self.canvas.original = self.canvas.current = None
        self.session.preview = self.session.landmarks = None
        self.canvas.update()
        self.filename.setText(Path(paths[0]).name)
        self._preview_grabbing = True
        self.btn_pick_preview.setEnabled(False)
        self.set_status("Đang chuẩn hóa ảnh…", "blue")

        def load():
            from photomaster.core.face_analysis import extract_preview_landmarks

            try:
                entry = self.session.sources.local(paths[0])
                small = np.array(entry.rgb(preview=True))
                lm = extract_preview_landmarks(small)
                self.after(0, self._file_ready, paths, small, lm, "", entry.identity)
            except Exception as exc:
                self.after(0, self._file_ready, paths, None, None, str(exc))

        threading.Thread(target=load, daemon=True).start()

    def _file_ready(self, paths, small, lm, error, identity=None):
        self.renderer.draft_mask = None
        self.session.local_identity = identity
        if self._is_closing:
            return
        self._preview_grabbing = False
        self.btn_pick_preview.setEnabled(True)
        if error:
            self.filename.setText("Chưa chọn ảnh")
            self.set_status("Không đọc được ảnh", "orange")
            QMessageBox.warning(self, "Lỗi đọc ảnh", error)
            return
        self.chk_batch.setChecked(False)
        self.session.paths = paths
        self.set_status(f"Độc lập · {len(paths)} ảnh · {Path(paths[0]).name}", "blue")
        self._accept_preview(small, lm)

    def _render_proof(self):
        """Run the export renderer off the GUI thread without writing a file."""
        if self._running or self._preview_grabbing or self._editing_mask or self._is_closing:
            return
        if self.chk_batch.isChecked() or not self.session.paths or self.session.preview is None:
            self.set_status("Mở một ảnh và tắt Hàng loạt để dựng thử.", "orange")
            return
        try:
            data = self._read_controls()
            validate_output(data)
            color = background_color(data)
        except ValueError as exc:
            self.set_status(str(exc), "orange")
            return
        data.update(proof=True, cut_engine=self.cut_engine.currentData(), studio=self.studio_edges.isChecked())
        path = self.session.paths[0]
        identity = self.session.local_identity
        self._generation += 1
        gen = self._generation
        self._preview_timer.stop()
        self._queued_preview = self._want_editor = False
        self._running = True
        _CANCEL_RUN.clear()
        self._set_run_button("DỪNG DỰNG THỬ", "#c0392b", True)
        self.set_status("Đang dựng ở kích thước xuất…", "blue")

        def work():
            from photomaster.core.image_source import file_identity

            result, error = None, ""
            try:
                if file_identity(path) != identity:
                    raise ValueError("Ảnh nguồn đã đổi. Hãy mở lại ảnh.")
                full, _ = self.renderer.process(path, data, color, _stop_requested)
                # thumbnail() mutates its input, so keep the full output intact for F2.
                result = full
                if max(full.size) > 1800:
                    factor = 1800 / max(full.size)
                    result = full.resize(tuple(max(1, round(v * factor)) for v in full.size),
                                         Image.Resampling.LANCZOS)
                if file_identity(path) != identity:
                    raise ValueError("Ảnh nguồn đã đổi. Hãy mở lại ảnh.")
                result = np.asarray(result)
            except InterruptedError:
                result = None
            except Exception as exc:
                result, error = None, str(exc)
            finally:
                self.after(0, self._finish_proof, gen, data.get("_candidate"), result, error)

        try:
            threading.Thread(target=work, daemon=True).start()
        except RuntimeError as exc:
            self._finish_proof(gen, None, None, str(exc))

    def _finish_proof(self, gen, candidate, result, error):
        cancelled = _stop_requested() or gen != self._generation
        self.reset_button()
        _CANCEL_RUN.clear()
        if self._is_closing:
            return
        if cancelled or result is None:
            self.set_status(error or "Đã dừng dựng thử.", "red" if error else "orange")
            return
        if candidate is not None:
            self.renderer.proof = candidate
        h, w, _ = result.shape
        self.canvas.current = QPixmap.fromImage(
            QImage(result.data, w, h, w * 3, QImage.Format_RGB888).copy()
        )
        self.canvas.update()
        self.ps_render.setText("Đang xem ↻")
        self.set_status("Đã dựng thử · F2 dùng lại khi ảnh và thiết lập còn khớp.", "green")

    def _request_stop(self):
        _CANCEL_RUN.set()
        self._set_run_button("ĐANG DỪNG…", "#888888", False)

    def _start_export(self, data):
        try:
            batch = self.chk_batch.isChecked()
            if batch:
                if not self.batch_src_dir or not Path(self.batch_src_dir).is_dir():
                    raise ValueError("Hãy chọn thư mục ảnh.")
                paths = batch_files(self.batch_src_dir)
            else:
                paths = data["selected_source_paths"]
                if not paths:
                    self._pick_preview_images()
                    if not self.session.paths:
                        return
                    return self.run_process()
            if not paths:
                raise ValueError("Không có ảnh đầu vào.")
            validate_output(data)
            color = background_color(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Kiểm tra đầu vào", str(exc))
            return
        if not self.ensure_destination():
            return
        data["save_dir"] = self.save_dir
        data["cut_engine"] = self.cut_engine.currentData()
        self._generation += 1
        self._preview_timer.stop()
        self._queued_preview = False
        data["studio"] = self.studio_edges.isChecked()
        self._want_editor = False
        data["folder_mode"] = batch
        data["keep_mask"] = self.keep_mask.isChecked()
        if data["chk_cut"] and data["cut_engine"] == 1:
            self.set_status("Đang chuẩn bị IS-Net…", "blue")
        self._running = True
        _CANCEL_RUN.clear()
        self._sync_mini_button()
        self._set_run_button("⏹ DỪNG", "#c0392b", True)
        threading.Thread(target=self._local_worker, args=(paths, data, color), daemon=True).start()

    def _local_worker(self, paths, data, color):
        outputs, errors = [], []
        report = None
        try:
            if data.get("folder_mode") and data.get("auto_regions"):
                from photomaster.core.batch_regions import begin_batch

                self.after(
                    0, self.set_status, "Chuẩn bị phân vùng · Lần đầu tải khoảng 16 MB…", "blue"
                )
                report = data["_regions"] = begin_batch(data)
                report.total = len(paths)
            for i, path in enumerate(paths, 1):
                if _stop_requested():
                    break
                self.after(
                    0, self.set_status, f"Độc lập · {i}/{len(paths)} · {Path(path).name}", "blue"
                )
                try:
                    if report:
                        report.start(i, path)
                    out, mask = self.renderer.process(path, data, color, _stop_requested)
                    masks = [mask] if data["keep_mask"] and mask is not None else []
                    dest = save_jpeg(
                        out, data["save_dir"], path, data["target_dpi"], _stop_requested
                    )
                    outputs.append(dest)
                    from photomaster.core.delivery import additional

                    additional(data, dest, _stop_requested, out)
                    if report:
                        report.record(output=dest)
                    if masks:
                        folder = dest.parent / "Masks"
                        try:
                            folder.mkdir(exist_ok=True)
                            with (folder / (dest.stem + ".png")).open("xb") as stream:
                                masks[0].save(stream, format="PNG")
                        except OSError as exc:
                            errors.append(f"{dest.name} đã lưu JPEG nhưng lỗi ghi mask — {exc}")
                except InterruptedError:
                    break
                except Exception as exc:
                    if report:
                        report.record(str(exc) or type(exc).__name__)
                        continue
                    errors.append(f"{Path(path).name} — {exc}")
                    _log_error("Độc lập", errors[-1])
        except InterruptedError:
            pass
        except Exception as exc:
            errors.append(str(exc))
        finally:
            self.after(
                0,
                self._local_done,
                outputs,
                errors,
                len(paths),
                data["chk_reopen"],
                _stop_requested(),
            )

            if report:
                self.after(0, self.batch_finished, report)

    def _local_done(self, outputs, errors, total, reopen, stopped):
        self.reset_button()
        label = "Đã dừng" if stopped else "Đã xuất"
        dest = str(outputs[-1] if total == 1 else outputs[-1].parent) if outputs else ""
        self.set_status(
            f"{label} {len(outputs)}/{total} · {dest}", "orange" if errors or stopped else "green"
        )
        if errors:
            QMessageBox.warning(self, "Lưu ý khi xuất ảnh", "\n".join(errors[:10]))
        if outputs and total == 1 and reopen and not stopped:
            if hasattr(self, "viewer"):
                self.viewer.close()
                self.viewer.deleteLater()
            self.viewer = QLabel(self)
            self.viewer.setWindowFlags(Qt.Window)
            self.viewer.setWindowTitle(outputs[0].name)
            self.viewer.setPixmap(
                QPixmap(str(outputs[0])).scaled(
                    640, 720, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
            self.viewer.show()

    def closeEvent(self, event):
        self._is_closing = True
        self._generation += 1
        self._preview_timer.stop()
        if self._busy_preview:
            event.ignore()
            QTimer.singleShot(150, self.close)
            return
        if self._running:
            self._request_stop()
            event.ignore()
            QTimer.singleShot(250, self.close)
        else:
            self.preferences.save()
            event.accept()

    def on_closing(self):
        self.close()
