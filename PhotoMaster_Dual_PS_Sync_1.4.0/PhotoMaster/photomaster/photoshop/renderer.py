"""Prepare source, compose UXP jobs and return results without accessing Qt."""

import json
import math
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from photomaster.core.face_analysis import (
    _downscale_preview_frame,
    _guided_filter_gray,
    auto_rotation,
    extract_preview_landmarks,
    fallback_probability,
)
from photomaster.core.framing import background_color, crop_parameters
from photomaster.core.validation import validate_output
from photomaster.diagnostics import _log_error
from photomaster.runtime import _stop_requested, data_dir


@dataclass
class PhotoshopResult:
    engine: str
    jpeg: str = ""
    backup: str = ""
    preview: Image.Image | None = None
    editor: tuple | None = None


class PhotoshopRenderer:
    def __init__(self, session):
        self.session = session

    def process(self, ps, data, source=None, multi=False):
        from .selection import prepare

        preview = data.get("preview", False)
        params = crop_parameters(data)
        spec = validate_output(data, photoshop=True)
        w, h = spec["w"], spec["h"]
        color = background_color(data)
        job = uuid.uuid4().hex
        backup = data_dir() / (job + "_source.png")
        retain = False
        try:
            # Reuse the exact matte for a new background or export, until PS history changes.
            key = (data.get("expected_id"), data["chk_cut"], data["refine"], data["srgb"])
            cache = self.session.proof_cache
            if cache and not multi and cache[0] == key and data.get("history") == cache[1]["state"]:
                cached = cache[1]
            else:
                cached = None
                self.session.proof_cache = None
            with tempfile.TemporaryDirectory(dir=data_dir()) as tmp:
                mask = Path(tmp) / "selection.raw"
                correction = Path(tmp) / "spill.rgb"
                proof = Path(tmp) / "preview.png"
                source = Path(source).resolve() if source else None
                stamp = source.stat() if source else None
                cfg = dict(
                    expectedId=None if source else data["expected_id"],
                    batchSource=str(source) if source else "",
                    maskPath=str(mask) if data["chk_cut"] else "",
                    srgb=data["srgb"],
                )
                if cached:
                    meta = cached
                    lm, eyes, engine = cached["lm"], cached["eyes"], cached["engine"]
                    source_w, source_h = cached["size"]
                    backup.write_bytes(cached["png"])
                    if cached["mask"]:
                        mask.write_bytes(cached["mask"])
                    if cached["spill"]:
                        correction.write_bytes(cached["spill"])
                else:
                    state = data.get("history") if not source else None
                    identity = (cfg["expectedId"], state)
                    entry = (
                        self.session.sources.get(identity) if state is not None and cfg["srgb"] else None
                    )
                    if entry and not data["chk_cut"]:
                        meta = {"state": state}
                    else:
                        raw = ps.run_pipeline(
                            "prepare_" + job,
                            ["BACKUP"],
                            dict(cfg, backupPath=str(backup), state=state, selectionOnly=bool(entry)),
                            timeout=150,
                        )
                        meta = json.loads(raw)
                        if state is not None and meta["state"] != state:
                            raise ValueError("Tài liệu Photoshop đã thay đổi.")
                    if entry and not backup.exists():
                        shutil.copyfile(entry.path, backup)
                    elif not entry and cfg["srgb"] and not source:
                        self.session.sources.photoshop((cfg["expectedId"], meta["state"]), backup)
                    with Image.open(backup) as im:
                        frame = np.array(im.convert("RGB"))
                    small = _downscale_preview_frame(frame)
                    lm = extract_preview_landmarks(small)
                    if not lm or lm["face_count"] != 1:
                        raise ValueError("Cần đúng một khuôn mặt để căn khung.")
                    sh, sw = small.shape[:2]
                    eyes = [(lm[k + "x"] / sw, lm[k + "y"] / sh) for k in ("l", "r")]
                    if math.dist(*[(x * sw, y * sh) for x, y in eyes]) < 8:
                        raise ValueError("Khoảng cách hai mắt quá nhỏ.")
                    engine = "Giữ nền gốc"
                    if data["chk_cut"]:
                        native = prepare(
                            frame,
                            eyes,
                            mask,
                            correction,
                            meta.get("selection"),
                            data["refine"] and data["srgb"],
                            fallback_probability,
                            _guided_filter_gray,
                            _stop_requested,
                        )
                        engine = "Select Subject" if native else "MediaPipe dự phòng"
                        if not native:
                            _log_error(
                                "Select Subject", "Vùng chọn thiếu hoặc không hợp lệ, dùng MediaPipe"
                            )
                    source_h, source_w = frame.shape[:2]
                    if data["chk_cut"] and not source:
                        self.session.sources.mask(
                            (cfg["expectedId"], meta["state"]),
                            Image.frombytes("L", (source_w, source_h), mask.read_bytes()),
                        )
                    del frame
                    if preview:
                        assets = [backup, mask, correction]
                        if sum(f.stat().st_size for f in assets if f.exists()) <= 96 * 1024**2:
                            self.session.proof_cache = (
                                key,
                                dict(
                                    state=meta["state"],
                                    lm=lm,
                                    eyes=eyes,
                                    engine=engine,
                                    size=(source_w, source_h),
                                    png=backup.read_bytes(),
                                    mask=mask.read_bytes() if mask.exists() else None,
                                    spill=correction.read_bytes() if correction.exists() else None,
                                ),
                            )
                if _stop_requested():
                    raise InterruptedError()
                if source and (
                    source.stat().st_mtime_ns != stamp.st_mtime_ns
                    or source.stat().st_size != stamp.st_size
                ):
                    raise ValueError("Tệp nguồn đã thay đổi khi xử lý.")
                if data["chk_cut"] and not source:
                    identity = (data["expected_id"], meta["state"])
                    if data.get("edit_mask"):
                        with Image.open(backup) as original:
                            rgb = np.asarray(original.convert("RGB"))
                        alpha = np.frombuffer(mask.read_bytes(), np.uint8).reshape(source_h, source_w)

                        return PhotoshopResult(engine, editor=(identity, rgb, alpha, color))
                    if self.session.mask_edit:
                        saved_key, edited = self.session.mask_edit
                        if saved_key != identity or edited.shape != (source_h, source_w):
                            raise ValueError("Ảnh PS đã đổi. Nhấn Lấy từ PS rồi sửa lại vùng chọn.")
                        mask.write_bytes(memoryview(edited))
                        engine += " · Đã sửa tay"
                rotation = data["rot_tune"]
                if data["auto_level"] and not data["manual_rot_override"]:
                    rotation = auto_rotation(lm)
                cfg.update(
                    engine=engine,
                    state=meta["state"],
                    sourceW=source_w,
                    sourceH=source_h,
                    correction=str(correction) if correction.exists() else "",
                    leftEyeX=eyes[0][0],
                    leftEyeY=eyes[0][1],
                    rightEyeX=eyes[1][0],
                    rightEyeY=eyes[1][1],
                    spec=dict(w=w, h=h),
                    dpi=data["target_dpi"],
                    eyeDist_pc=params["final_dist_pc"],
                    eyeY_pc=params["final_eye_y_pc"],
                    shift=params["final_dx_norm"],
                    rotation=rotation,
                    bright=data["bright_tune"],
                    contrast=data["contrast_tune"],
                    bgType=1,
                    hexColor=bytes(color).hex(),
                    caf=data["caf"] and not data["chk_cut"],
                    sharp=data["sharp"],
                    psd=data["psd"],
                    previewPath=str(proof) if preview else "",
                    reopen=not multi and data["chk_reopen"],
                    keep=not multi and not data["chk_reopen"],
                    folder=str(
                        Path(data["save_dir"]).resolve()
                        / time.strftime("%Y")
                        / time.strftime("thang %m")
                    ),
                    base=time.strftime("%d-%Hh%Mm%S") + "_PM_" + job[:12],
                )
                result = ps.run_pipeline("render_" + job, ["PORTRAIT"], cfg, timeout=180)
                if preview:
                    with Image.open(proof) as im:
                        im.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
                        rgb = im.convert("RGB")

                    return PhotoshopResult(engine, preview=rgb)
                if not result:
                    raise RuntimeError("Photoshop không trả về đường dẫn JPEG.")
                retain = not multi
                return PhotoshopResult(engine, jpeg=result, backup=str(backup) if retain else "")
        finally:
            if not preview:
                self.session.proof_cache = None
            if not retain:
                backup.unlink(missing_ok=True)
