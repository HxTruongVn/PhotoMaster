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
        self._prepared = None
        self.draft_mask = None
        self.proof = None

    def proof_key(self, key, params, color, data):
        # Source cache entry owns the landmarks. Edits are replaced on apply/undo.
        return (
            key, params, color, data.get("repair", True), data.get("caf", False),
            dict(data.get("caf_options") or {}), data.get("target_dpi"),
        )

    def dependencies(self):
        s = self.session
        return self.cache, s.mask_edit, s.automatic, s.layer_stack, s.analysis

    def process(self, path, data, color, stop):
        with self.lock:
            segmentation.checkpoint(stop)
            validate_output(data)
            file = Path(path).resolve()
            identity = file_identity(file)
            key = (
                identity,
                data["chk_cut"],
                data["cut_engine"],
                data.get("studio", True),
            )
            if data["cut_engine"] == 3 and data["chk_cut"]:
                from photomaster.core.matting import location

                try:
                    stamp = location().stat().st_mtime_ns
                except OSError:
                    stamp = None
                key = (*key, stamp)
            if not self.cache or self.cache[0] != key:
                self.cache = self.proof = None
                self._prepared = None
                entry = self.session.sources.local(file)
                if identity != entry.identity:
                    raise ValueError("Tệp đã thay đổi. Hãy mở lại.")
                src = entry.rgb()
                small = np.asarray(entry.rgb(preview=True))
                lm = self.session.landmarks if self.session.local_identity == identity else None
                if not lm:
                    lm = extract_preview_landmarks(small)
                from photomaster.core.body_regions import check_face

                check_face(lm)
                mask = None
                if data["chk_cut"]:
                    mask = segmentation.estimate(
                        src, _quick_segment, _guided_filter_gray, stop, key[2], key[3]
                    )
                segmentation.checkpoint(stop)
                self.cache = (key, src, mask, lm, small.shape[1::-1])
            _, src, mask, lm, preview_size = self.cache
            params = crop_parameters(data, lm)
            if data["auto_level"] and not data["manual_rot_override"]:
                params["final_rot_deg"] = -auto_rotation(lm)
            batch = data.get("_regions")
            single = not (batch or data.get("folder_mode") or data.get("preview"))
            if single:
                signature = self.proof_key(key, params, color, data)
                cached = self.proof
                if cached and cached[0] == signature and all(
                    old is current for old, current in zip(cached[1], self.dependencies())
                ):
                    return cached[2], cached[3]
                self.proof = None
            elif not data.get("preview"):
                self.proof = None
            auto = None
            if batch:
                small = np.asarray(src.resize(preview_size, Image.Resampling.LANCZOS))
                auto = batch.process(src, small, lm, params, identity=identity)
                if auto:
                    src = auto.compose(src)
            stack = self.session.combined() if not data.get("folder_mode") else None
            if stack and not data.get("folder_mode") and stack.identity[0] == identity[0]:
                if stack.identity != identity:
                    raise ValueError("Ảnh đã đổi từ lúc tạo lớp. Hãy mở lại.")
                src = stack.compose(src)
                auto = stack
            from photomaster.caf.core import portrait

            if data.get("preview"):
                spec = params["spec"]
                factor = min(1, 800 / max(spec["w"], spec["h"]))
                params["spec"] = {k: max(1, round(spec[k] * factor)) for k in ("w", "h")}

            def finish():
                crop = render(src, preview_size, lm, params, (255, 255, 255))
                alpha = None
                if mask is not None:
                    alpha = transform_frame(mask, preview_size, lm, params, 0)
                    crop = Image.composite(crop, Image.new("RGB", crop.size, color), alpha)
                if data.get("preview"):
                    self.draft_mask = (
                        None
                        if mask is None
                        else (
                            identity,
                            self.session.mask_edit,
                            self.session.layer_preview,
                            data["cut_engine"],
                            data.get("repair", True),
                            mask.resize(preview_size, Image.Resampling.BILINEAR),
                        )
                    )
                out = portrait(src, preview_size, lm, params, crop, data, stop, alpha)
                if single and data.get("proof"):
                    segmentation.checkpoint(stop)
                    data["_candidate"] = (signature, self.dependencies(), out, alpha)
                return out, alpha

            if mask is None:
                return finish()
            manual = self.session.mask_edit and not data.get("folder_mode")
            # Only reuse unedited source-space data. Keep a single bounded entry.
            reusable = (
                not (manual or auto or batch or data.get("folder_mode"))
                and src.width * src.height <= 6000000
            )
            analysis = getattr(self.session, "analysis", None)
            if (
                reusable
                and self._prepared
                and self._prepared[0] == data.get("repair", True)
                and self._prepared[1] is analysis
            ):
                _, _, src, mask = self._prepared
                return finish()
            if data.get("repair", True) and not manual:
                regions = (
                    getattr(batch, "regions", None)
                    if batch
                    else (analysis[1] if analysis and analysis[0] == identity else None)
                )
                mask = segmentation.repair_holes(mask, lm, preview_size, regions)
            if self.session.mask_edit and not data.get("folder_mode"):
                saved_key, edited = self.session.mask_edit
                if saved_key == identity:
                    mask = Image.fromarray(edited)
                elif saved_key[0] == identity[0]:
                    raise ValueError("Tệp nguồn đã thay đổi. Mở lại ảnh trước khi xuất.")
            segmentation.checkpoint(stop)
            if auto:
                mask = auto.subject_mask(mask)
            if data.get("studio", True) and not (
                self.session.mask_edit and not data.get("folder_mode")
            ):
                corrected = segmentation.clean_spill(np.asarray(src), np.asarray(mask), stop)
                if corrected is not None:
                    src = Image.fromarray(corrected)
            if reusable:
                self._prepared = (data.get("repair", True), analysis, src, mask)
            return finish()
