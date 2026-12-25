"""Low-resolution compositing with stale-result protection."""

import threading

import cv2
import numpy as np
from PIL import Image

from photomaster.core.face_analysis import _guided_filter_gray, _quick_segment
from photomaster.core.framing import background_color, transform_frame
from photomaster.runtime import _stop_requested


class QuickPreviewMixin:
    def _resume_quick(self):
        if (
            not self._running
            and not self._preview_grabbing
            and not self._editing_mask
            and self.preview_kind.text().endswith("Đang tách nền…")
        ):
            self._on_tune_preview_changed()

    def _cancel_quick(self, clear=False):
        self._quick_target = None
        self._quick_timer.stop()
        if clear:
            self._quick_ready = None
            self._quick_source += 1
            self.preview_kind.clear()

    def _quick_composite(self, source, crop, p):
        """Reuse one source-space matte across all geometry and colour changes."""
        self.preview_kind.setToolTip("")
        self.preview_kind.setText("Xem nhanh · Nền gốc")
        if not self.chk_cut.isChecked() or not self.session.document_id:
            self._cancel_quick()
            return crop
        try:
            color = background_color(
                {
                    "chk_cut": True,
                    "bg_mode": self.bg_mode.currentText(),
                    "hex_input": self.hex_input.text(),
                }
            )
        except ValueError:
            self._cancel_quick()
            self.preview_kind.setText("Xem nhanh · Kiểm tra mã màu nền")
            return crop
        refine = self.ps_options["refine"].isChecked() and self.ps_options["srgb"].isChecked()
        mat = None
        matte_id = 0
        label = "MediaPipe"
        if self.session.mask_edit:
            identity, mat = self.session.mask_edit
            if identity != (self.session.document_id, self.session.document_state):
                self._cancel_quick()
                self.preview_kind.setText("Ảnh đã đổi · Nhấn Lấy từ PS")
                return crop
            matte_id = id(mat)
            label = "Vùng đã sửa"
        elif self.session.proof_cache:
            cache_key, proof = self.session.proof_cache
            if (
                cache_key
                == (
                    self.session.document_id,
                    True,
                    self.ps_options["refine"].isChecked(),
                    self.ps_options["srgb"].isChecked(),
                )
                and proof["state"] == self.session.document_state
                and proof["mask"]
            ):
                mat = np.frombuffer(proof["mask"], np.uint8).reshape(proof["size"][::-1])
                matte_id = id(proof["mask"])
                label = "Mặt nạ từ bản PS"
        # Hold a strong reference while cached to prevent identity reuse between edits.
        token = (self._quick_source, self.session.document_id, refine, label, matte_id)
        if self._quick_ready and self._quick_ready[0] == token:
            self._cancel_quick()
            _, alpha, _, error = self._quick_ready
            if error:
                self.preview_kind.setText("Chưa tách được · Thử xem bằng PS")
                self.preview_kind.setToolTip(error)
                return crop
            self.preview_kind.setToolTip("")
            self.preview_kind.setText("Xem nhanh · " + label)
            alpha = transform_frame(alpha, source.size, self.session.landmarks, p, 0)
            return Image.composite(crop, Image.new("RGB", crop.size, color), alpha)
        self.preview_kind.setText("Xem nhanh · Đang tách nền…")
        if not self._quick_target or self._quick_target[0] != token:
            self._quick_target = (token, source, mat)
            if not self._quick_busy:
                self._quick_timer.start(45)
        return crop

    def _launch_quick(self):
        if self._quick_busy or not self._quick_target or self._running or self._preview_grabbing:
            return
        job = self._quick_target
        token, source, mat = job
        self._quick_busy = True

        def stopped():
            return self._quick_target is not job or _stop_requested() or self._is_closing

        def worker():
            alpha = None
            error = ""
            try:
                if mat is not None:
                    alpha = Image.fromarray(cv2.resize(mat, source.size, interpolation=cv2.INTER_AREA))
                else:
                    from photomaster.core import segmentation

                    alpha = segmentation.estimate(
                        source, _quick_segment, _guided_filter_gray, stopped, 0, token[2]
                    )
            except InterruptedError:
                pass
            except Exception as exc:
                error = str(exc) or type(exc).__name__
            finally:
                self.after(0, self._finish_quick, job, alpha, error)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_quick(self, job, alpha, error):
        self._quick_busy = False
        if self._is_closing or self._running or self._preview_grabbing or self._editing_mask:
            return
        if self._quick_target is not job:
            if self._quick_target:
                self._quick_timer.start(1)
            return
        self._quick_target = None
        if alpha is None and not error:
            return
        self._quick_ready = (job[0], alpha, job[2], error)
        self._on_tune_preview_changed()
