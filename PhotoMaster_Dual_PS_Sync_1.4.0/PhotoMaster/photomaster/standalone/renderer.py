"""Render a standalone frame. Alpha and manual edits stay in source coordinates."""

import threading
from pathlib import Path

import numpy as np
from PIL import Image

from photomaster.core import segmentation
from photomaster.core.face_analysis import (
    _guided_filter_gray,
    _quick_segment,
    auto_rotation,
    extract_preview_landmarks,
)
from photomaster.core.framing import crop_parameters, render, transform_frame
from photomaster.core.image_source import file_identity
from photomaster.core.validation import validate_output


class StandaloneRenderer:
    def __init__(self, session):
        self.session = session
        self.lock = threading.Lock()
        self.cache = None

    def process(self, path, data, color, stop):
        with self.lock:
            segmentation.checkpoint(stop)
            validate_output(data)
            params = crop_parameters(data)
            file = Path(path).resolve()
            identity = file_identity(file)
            key = (identity, data["chk_cut"], data["cut_engine"], data.get("studio", True))
            if not self.cache or self.cache[0] != key:
                self.cache = None
                entry = self.session.sources.local(file)
                if identity != entry.identity:
                    raise ValueError("Tệp đã thay đổi. Hãy mở lại.")
                src = entry.rgb()
                small = np.asarray(entry.rgb(preview=True))
                lm = extract_preview_landmarks(small)
                if not lm or lm["face_count"] != 1:
                    raise ValueError("Ảnh cần đúng một khuôn mặt")
                mask = None
                if data["chk_cut"]:
                    mask = segmentation.estimate(
                        src, _quick_segment, _guided_filter_gray, stop, key[2], key[3]
                    )
                    self.session.sources.mask(identity, mask)
                segmentation.checkpoint(stop)
                self.cache = (key, src, mask, lm, small.shape[1::-1])
            _, src, mask, lm, preview_size = self.cache
            if data["auto_level"] and not data["manual_rot_override"]:
                params["final_rot_deg"] = -auto_rotation(lm)
            crop = render(src, preview_size, lm, params, (255, 255, 255))
            if mask is None:
                return crop, None
            if self.session.mask_edit and not data.get("folder_mode"):
                saved_key, edited = self.session.mask_edit
                if saved_key == identity:
                    mask = Image.fromarray(edited)
                elif saved_key[0] == identity[0]:
                    raise ValueError("Tệp nguồn đã thay đổi. Mở lại ảnh trước khi xuất.")
            segmentation.checkpoint(stop)
            alpha = transform_frame(mask, preview_size, lm, params, 0)
            return Image.composite(crop, Image.new("RGB", crop.size, color), alpha), alpha
