"""Shared frame geometry and the mapping from UI controls to render parameters."""

import math

from PIL import Image

from .presets import output_spec


def crop_parameters(data, lm=None):
    p = dict(
        spec=output_spec(data),
        final_dist_pc=max(0.05, data["sld_dist"] / 100),
        final_eye_y_pc=max(0.05, min(0.95, 1 - data["sld_y"] / 100)),
        final_dx_norm=data.get("move_x", 0) / 100,
        final_rot_deg=data.get("rot_tune", 0),
        final_bright=data.get("bright_tune", 0),
        final_contrast=data.get("contrast_tune", 0),
    )

    if data.get("hair_fit") and lm and lm.get("hair_top") is not None:
        span = math.hypot(lm["rx"] - lm["lx"], lm["ry"] - lm["ly"])
        eye = (lm["ly"] + lm["ry"]) * 0.5
        spec = p["spec"]
        if span >= 8 and spec["h"] > 0 and spec["w"] > 0:
            ratio = spec["w"] / spec["h"]
            # Reserve 10% above visible hair, at least 8% below the chin.
            needed = lm["chin_y"] - lm["hair_top"]
            if needed > 0:
                p["final_dist_pc"] = min(p["final_dist_pc"], 0.82 * span / (needed * ratio))
                height = span / (ratio * p["final_dist_pc"])
                p["final_eye_y_pc"] = 0.10 + (eye - lm["hair_top"]) / height
    return p


def background_color(data):
    if not data["chk_cut"] or data["bg_mode"] == "Trắng":
        return (255, 255, 255)
    if data["bg_mode"] == "Xanh":
        return (39, 114, 208)
    code = data["hex_input"].strip().lstrip("#")
    if len(code) != 6 or any(c not in "0123456789abcdefABCDEF" for c in code):
        raise ValueError("Mã màu cần 6 ký tự HEX.")
    return tuple(bytes.fromhex(code))


def transform_frame(src, preview_size, lm, p, color):
    if not lm or lm["face_count"] != 1:
        raise ValueError("Ảnh cần đúng một khuôn mặt")
    w, h = p["spec"]["w"], p["spec"]["h"]
    if min(w, h) < 1 or max(w, h) > 16000 or w * h > 24000000:
        raise ValueError("Khung quá nhỏ hoặc vượt 16.000 px mỗi cạnh / 24 MP")
    pw, ph = preview_size
    span = math.hypot(lm["rx"] - lm["lx"], lm["ry"] - lm["ly"])
    if span < 8:
        raise ValueError("Khoảng cách hai mắt quá nhỏ để căn chính xác")
    scale = span / (p["final_dist_pc"] * w)
    theta = math.radians(p["final_rot_deg"])
    a, b = scale * math.cos(theta), scale * math.sin(theta)
    x, y = w * (0.5 + p["final_dx_norm"]), h * p["final_eye_y_pc"]
    mx, my = (lm["lx"] + lm["rx"]) / 2, (lm["ly"] + lm["ry"]) / 2
    sx, sy = src.width / pw, src.height / ph
    inverse = (sx * a, sx * b, sx * (mx - a * x - b * y), -sy * b, sy * a, sy * (my + b * x - a * y))
    return src.transform(
        (w, h), Image.Transform.AFFINE, inverse, resample=Image.Resampling.BICUBIC, fillcolor=color
    )


def render(src, preview_size, lm, p, color, mask_fn=None):
    out = transform_frame(src, preview_size, lm, p, color)
    contrast = max(0.2, 1 + p["final_contrast"] / 100)
    bright = p["final_bright"] * 1.2
    if bright or contrast != 1:
        lut = [max(0, min(255, int((v - 127.5) * contrast + 127.5 + bright))) for v in range(256)]
        out = out.point(lut * 3)
    if mask_fn:
        alpha = mask_fn(out)
        out = Image.composite(out, Image.new("RGB", out.size, color), alpha)
    return out
