"""Prepare source, compose UXP jobs and return results without accessing Qt."""

import json
import math
import shutil
import tempfile
from photomaster.core.image_io import output_path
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
    caf_patch: tuple | None = None


class PhotoshopRenderer:
    def __init__(self, session):
        self.session = session

    def process(self, ps, data, source=None, multi=False):
        from .selection import prepare
        from .portrait import export

        preview = data.get("preview", False)
        params = crop_parameters(data)
        spec = validate_output(data, photoshop=True)
        w, h = spec["w"], spec["h"]
        color = background_color(data)
        job = uuid.uuid4().hex
        backup = data_dir() / (job + "_source.png")
        retain = False
        auto = None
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
                    from photomaster.core.body_regions import check_face

                    check_face(lm)
                    params = crop_parameters(data, lm)
                    if source and data.get("_regions"):
                        auto = data["_regions"].process(
                            Image.fromarray(frame), small, lm, params, photoshop=True
                        )
                        if auto:
                            cfg["regions"] = export(auto, tmp)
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
                params = crop_parameters(data, lm)
                if (
                    data.get("repair", True)
                    and data["chk_cut"]
                    and (source or not self.session.mask_edit)
                ):
                    from photomaster.core.segmentation import repair_holes

                    analysis = getattr(self.session, "analysis", None)
                    regions = (
                        getattr(data.get("_regions"), "regions", None)
                        if source
                        else (
                            analysis[1]
                            if analysis and analysis[0] == (data["expected_id"], meta["state"])
                            else None
                        )
                    )
                    matte = Image.frombytes("L", (source_w, source_h), mask.read_bytes())
                    pw, ph = (source_w, source_h)
                    factor = min(1, 640 / max(pw, ph))
                    mask.write_bytes(
                        repair_holes(
                            matte, lm, (max(1, round(pw * factor)), max(1, round(ph * factor))), regions
                        ).tobytes()
                    )
                if data["chk_cut"] and not source:
                    identity = (data["expected_id"], meta["state"])
                    if data.get("edit_mask"):
                        rgb = None
                        if data["edit_mask"] != "photoshop":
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
                stack = self.session.combined() if not source else None
                if stack:
                    if stack.identity != (data["expected_id"], meta["state"]) or stack.size != (
                        source_w,
                        source_h,
                    ):
                        raise ValueError("Ảnh PS đã đổi. Hãy lấy lại ảnh.")
                    if not data["srgb"]:
                        raise ValueError("Bật sRGB để khớp màu các lớp chỉnh vùng.")
                    cfg["regions"] = export(stack, tmp)
                active = auto if source else stack
                if active and (active.warp or active.extension is not None) and data["chk_cut"]:
                    matte = Image.frombytes("L", (source_w, source_h), mask.read_bytes())
                    mask.write_bytes(active.subject_mask(matte).tobytes())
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
                    caf=data["caf"],
                    sharp=data["sharp"],
                    psd=data["psd"],
                    previewPath=str(proof) if preview else "",
                    reopen=not preview and not multi and data["chk_reopen"],
                    keep=not preview and not multi and not data["chk_reopen"],
                )
                candidate = None
                if cfg["caf"]:
                    from photomaster.caf.photoshop import prepare as prepare_caf

                    candidate = prepare_caf(
                        ps, cfg, data, tmp, _stop_requested,
                        cached=None if multi or preview else self.session.caf_patch,
                    )
                    if source and (
                        source.stat().st_mtime_ns != stamp.st_mtime_ns
                        or source.stat().st_size != stamp.st_size
                    ):
                        raise ValueError("Ảnh nguồn thay đổi khi chạy CAF.")
                if preview:
                    cfg.update(folder="", base="")
                    result = ps.run_pipeline("render_" + job, ["PORTRAIT"], cfg, timeout=180)
                else:
                    with output_path(data["save_dir"], standalone=False) as dest:
                        cfg.update(folder=str(dest.parent), base=dest.stem)
                        result = ps.run_pipeline("render_" + job, ["PORTRAIT"], cfg, timeout=180)
                if preview:
                    if not proof.is_file():
                        raise RuntimeError("Bridge chưa trả ảnh xem trước PNG. Kiểm tra nhật ký Bridge.")
                    with Image.open(proof) as im:
                        im.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
                        rgb = im.convert("RGB")

                    patch = None
                    if candidate and not _stop_requested():
                        signature, path = candidate
                        # Older Bridges still return a valid PNG without the optional patch.
                        if path.is_file() and path.stat().st_size == w * h * 3:
                            patch = (signature, path.read_bytes())
                        elif cfg.get("cafCachePath"):
                            engine += " · F2 sẽ dựng lại CAF"
                    return PhotoshopResult(engine, preview=rgb, caf_patch=patch)
                if not result:
                    raise RuntimeError("Photoshop không trả về đường dẫn JPEG.")
                from photomaster.core.delivery import additional

                additional(data, result, _stop_requested)
                retain = not multi
                return PhotoshopResult(engine, jpeg=result, backup=str(backup) if retain else "")
        finally:
            if not preview:
                self.session.proof_cache = None
            if not retain:
                backup.unlink(missing_ok=True)
