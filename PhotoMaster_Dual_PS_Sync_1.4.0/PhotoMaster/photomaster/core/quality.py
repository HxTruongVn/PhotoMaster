"""Estimates derived from the preview frame for framing warnings."""

import math

import cv2
import numpy as np


def render_crop_box_preview(
    full_rgb,
    lm_data,
    spec,
    final_dist_pc,
    final_eye_y_pc,
    dx_norm=0.0,
    rot_deg=0.0,
    bright_delta=0,
    contrast_delta=0,
    max_tilt_deg=3.0,
):
    h, w = full_rgb.shape[:2]
    work = full_rgb.copy()

    if abs(rot_deg) > 0.01:
        mat = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), -float(rot_deg), 1.0)
        work = cv2.warpAffine(
            work, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
    else:
        mat = None

    bright = float(bright_delta) * 1.2
    contrast = max(0.2, 1.0 + contrast_delta / 100.0)
    if abs(bright) > 0.01 or abs(contrast - 1.0) > 0.001:
        work = np.clip((work.astype(np.float32) - 127.5) * contrast + 127.5 + bright, 0, 255).astype(
            np.uint8
        )

    photo_h_mm = float(spec.get("h_mm", 45.0))
    min_head_mm = float(spec.get("head_min", 32.0))
    max_head_mm = float(spec.get("head_max", 36.0))
    strict_mode = bool(spec.get("strict", False))

    if lm_data is None:
        gray = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
        brightness = float(np.mean(gray))
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        return {
            "overlay_rgb": work,
            "strict": strict_mode,
            "head_mm": 0.0,
            "min_head_mm": min_head_mm,
            "max_head_mm": max_head_mm,
            "tilt_deg": 0.0,
            "offset_mm": 0.0,
            "brightness": round(brightness, 1),
            "sharpness": round(sharpness, 1),
            "checks": {
                "single_face": False,
                "head_size": False,
                "in_frame": False,
                "tilt": False,
                "centered": False,
                "brightness": 75.0 <= brightness <= 225.0,
                "sharpness": sharpness >= 35.0,
            },
        }

    def _xform_pt(px, py):
        if mat is None:
            return px, py
        nx = mat[0, 0] * px + mat[0, 1] * py + mat[0, 2]
        ny = mat[1, 0] * px + mat[1, 1] * py + mat[1, 2]
        return nx, ny

    lx, ly = _xform_pt(lm_data["lx"], lm_data["ly"])
    rx, ry = _xform_pt(lm_data["rx"], lm_data["ry"])
    _, top_y = _xform_pt((lx + rx) * 0.5, lm_data["top_y"])
    _, chin_y = _xform_pt((lx + rx) * 0.5, lm_data["chin_y"])

    eye_span = max(8.0, math.hypot(rx - lx, ry - ly))
    aspect = float(spec["w"]) / max(1.0, float(spec["h"]))

    crop_w = eye_span / max(0.05, float(final_dist_pc))
    crop_h = crop_w / max(0.2, aspect)

    eye_mid_x = (lx + rx) * 0.5
    eye_mid_y = (ly + ry) * 0.5

    x1 = eye_mid_x - crop_w * (0.5 + dx_norm)
    y1 = eye_mid_y - crop_h * float(final_eye_y_pc)
    x2 = x1 + crop_w
    y2 = y1 + crop_h

    ix1 = int(np.clip(round(x1), 0, w - 1))
    iy1 = int(np.clip(round(y1), 0, h - 1))
    ix2 = int(np.clip(round(x2), ix1 + 1, w))
    iy2 = int(np.clip(round(y2), iy1 + 1, h))

    crop_roi = work[iy1:iy2, ix1:ix2]
    gray_roi = (
        cv2.cvtColor(crop_roi, cv2.COLOR_RGB2GRAY)
        if crop_roi.size > 0
        else cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
    )
    brightness = float(np.mean(gray_roi))
    sharpness = float(cv2.Laplacian(gray_roi, cv2.CV_64F).var())

    px_per_mm = crop_h / max(1.0, photo_h_mm)
    head_mm = max(0.0, (chin_y - top_y) / px_per_mm)
    tilt_deg = math.degrees(math.atan2(ry - ly, rx - lx))
    crop_cx = (x1 + x2) * 0.5
    offset_mm = (eye_mid_x - crop_cx) / px_per_mm

    in_frame = (
        (top_y >= y1 + 0.015 * crop_h) and (chin_y <= y2 - 0.015 * crop_h) and (x1 <= lx) and (rx <= x2)
    )
    head_ok = (
        (min_head_mm <= head_mm <= max_head_mm)
        if strict_mode
        else (0.45 * photo_h_mm <= head_mm <= 0.85 * photo_h_mm)
    )

    checks = {
        "single_face": lm_data["face_count"] == 1,
        "head_size": head_ok,
        "in_frame": in_frame,
        "tilt": abs(tilt_deg) <= max_tilt_deg,
        "centered": abs(offset_mm) <= (2.0 if strict_mode else 4.0),
        "brightness": 75.0 <= brightness <= 225.0,
        "sharpness": sharpness >= 35.0,
    }

    dimmed = (work.astype(np.float32) * 0.42).astype(np.uint8)
    dimmed[iy1:iy2, ix1:ix2] = work[iy1:iy2, ix1:ix2]
    overlay = dimmed

    thick = max(1, min(w, h) // 360)
    box_col = (46, 204, 113) if checks["head_size"] else (255, 200, 40)

    cv2.rectangle(overlay, (ix1, iy1), (ix2 - 1, iy2 - 1), box_col, thick + 1)

    mid_crop_x = int(np.clip(round(crop_cx), ix1, ix2 - 1))
    step = max(8, (iy2 - iy1) // 24)
    for y in range(iy1, iy2, step):
        cv2.line(
            overlay, (mid_crop_x, y), (mid_crop_x, min(iy2 - 1, y + step // 2)), (220, 220, 220), thick
        )

    eye_line_y = int(np.clip(round(eye_mid_y), iy1, iy2 - 1))
    cv2.line(overlay, (ix1 + 4, eye_line_y), (ix2 - 5, eye_line_y), (52, 152, 219), thick + 1)
    cv2.circle(overlay, (int(round(lx)), int(round(ly))), max(3, thick + 2), (52, 152, 219), -1)
    cv2.circle(overlay, (int(round(rx)), int(round(ry))), max(3, thick + 2), (52, 152, 219), -1)

    top_line_y = int(np.clip(round(top_y), iy1, iy2 - 1))
    chin_line_y = int(np.clip(round(chin_y), iy1, iy2 - 1))
    head_col = (46, 204, 113) if checks["head_size"] else (231, 76, 60)
    pad_x = max(6, int((ix2 - ix1) * 0.12))
    cv2.line(overlay, (ix1 + pad_x, top_line_y), (ix2 - pad_x, top_line_y), head_col, thick + 1)
    cv2.line(overlay, (ix1 + pad_x, chin_line_y), (ix2 - pad_x, chin_line_y), head_col, thick + 1)

    ruler_x = min(ix2 - 10, ix1 + pad_x)
    cv2.line(overlay, (ruler_x, top_line_y), (ruler_x, chin_line_y), head_col, thick + 1)
    font_scale = max(0.45, min(w, h) / 820.0)
    cv2.putText(
        overlay,
        f"{head_mm:.1f}mm",
        (ruler_x + 5, max(iy1 + 18, (top_line_y + chin_line_y) // 2)),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        head_col,
        thick + 1,
        cv2.LINE_AA,
    )

    return {
        "overlay_rgb": overlay,
        "strict": strict_mode,
        "head_mm": round(head_mm, 1),
        "min_head_mm": min_head_mm,
        "max_head_mm": max_head_mm,
        "tilt_deg": round(tilt_deg, 1),
        "offset_mm": round(offset_mm, 1),
        "brightness": round(brightness, 1),
        "sharpness": round(sharpness, 1),
        "checks": checks,
    }
