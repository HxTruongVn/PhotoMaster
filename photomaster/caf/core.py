"""Output-coordinate CAF. White means missing, never infer holes from RGB."""

from dataclasses import dataclass
import math
import numpy as np
import cv2
from PIL import Image
from .engines import fill


@dataclass(frozen=True)
class Masks:
    missing: Image.Image
    generation: Image.Image
    blend: Image.Image
    overlap: int
    feather: int


def check_size(size):
    w, h = size
    if min(w, h) < 2 or max(w, h) > 16000 or w * h > 24000000:
        raise ValueError("Khung CAF cần 2–16.000 px mỗi cạnh và tối đa 24 MP.")


def masks(missing, overlap=1, feather=0):
    check_size(missing.size)
    if not 0 <= overlap <= 10 or not 0 <= feather <= min(5, overlap):
        raise ValueError("Feather phải nằm trong Overlap. Giới hạn lần lượt là 5% và 10%.")
    unit = min(missing.size) / 100
    ov, ft = [math.floor(unit * v + 0.5) for v in (overlap, feather)]
    m = missing.convert("L").point([0] * 128 + [255] * 128)
    if not m.getbbox() or not ov:
        return Masks(m, m, m, ov, ft)
    # Only grow from actual holes. The untouched sides of a canvas remain unchanged.
    d = cv2.distanceTransform(255 - np.asarray(m), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    gen = Image.fromarray((d <= ov).astype("uint8") * 255)
    blend = m
    if ft:
        d *= -1 / (ft + 1)
        d += 1
        np.clip(d, 0, 1, out=d)
        d *= 255
        blend = Image.fromarray(np.rint(d).astype("uint8"))
    return Masks(m, gen, blend, ov, ft)


def extract(image, plan, engine, stop=lambda: False):
    if image.size != plan.missing.size:
        raise ValueError("Sai kích thước mask CAF.")
    if stop():
        raise InterruptedError()
    if not plan.missing.getbbox():
        return None
    if plan.generation.getextrema()[0] == 255:
        raise ValueError("Không còn vùng nguồn để bù. Giảm Overlap hoặc đổi khung.")
    generated = fill(image, plan.generation, engine, stop)
    if stop():
        raise InterruptedError()
    if generated.size != image.size:
        raise ValueError("Kích thước kết quả CAF không khớp.")
    patch = Image.new("RGBA", image.size)
    patch.paste(generated, (0, 0), plan.blend.point(lambda v: 255 if v else 0))
    patch.putalpha(plan.blend)
    return patch


def options(data):
    return data.get("caf_options") or dict(engine="photoshop", overlap=1.0, feather=0.0)


def edge_samples(missing):
    """Map out-of-frame pixels to the nearest real edge, never compare RGB."""
    hole = np.asarray(missing)
    edge = (cv2.dilate(hole, np.ones((3, 3), np.uint8)) > 0) & (hole == 0)
    if not edge.any():
        raise ValueError("Khung nằm ngoài ảnh, hãy căn lại.")
    _, labels = cv2.distanceTransformWithLabels(
        (~edge).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    indices = np.zeros(int(labels.max()) + 1, np.int32)
    indices[labels[edge]] = np.flatnonzero(edge)
    outside = hole > 0
    return outside, indices[labels[outside]]


def target_mask(missing, alpha=None):
    """Restrict the geometric gap by the already edited portrait mask."""
    if not missing.getbbox():
        return None
    if alpha is not None:
        if alpha.size != missing.size or alpha.mode != "L":
            raise ValueError("Mask chủ thể không khớp khung.")
        outside, donors = edge_samples(missing)
        visible = np.asarray(alpha).ravel()[donors] >= 128
        if not visible.any():
            return None
        target = np.zeros(missing.size[::-1], np.uint8)
        target[outside] = visible.astype(np.uint8) * 255
        missing = Image.fromarray(target)
    return missing


def plan_frame(missing, cfg, alpha=None):
    missing = target_mask(missing, alpha)
    if missing is None:
        return None
    plan = masks(missing, cfg["overlap"], cfg["feather"])
    if alpha is not None:
        keep = np.maximum(np.asarray(missing), np.asarray(alpha))
        plan = Masks(
            missing,
            Image.fromarray(np.where(keep >= 128, np.asarray(plan.generation), 0).astype(np.uint8)),
            Image.fromarray(np.minimum(keep, np.asarray(plan.blend))),
            plan.overlap,
            plan.feather,
        )
    if plan.generation.getextrema()[0] == 255:
        raise ValueError("Không còn vùng nguồn để bù. Giảm Overlap hoặc đổi khung.")
    return plan


def complete(image, missing, data, stop, alpha=None, quick=False):
    if not data.get("caf") or not missing.getbbox():
        return image, None
    if stop():
        raise InterruptedError()
    if data.get("chk_cut") and alpha is None:
        raise ValueError("Thiếu mask chủ thể sau khi căn khung.")
    if quick:
        # Only indicate missing content. Never sample colour from a neighbour.
        target = target_mask(missing, alpha)
        if target is None:
            return image, None
        tint = Image.new("RGB", image.size, (255, 112, 20))
        overlay = Image.composite(tint, image, target.point(lambda v: v * 0.46))
        return overlay, None
    cfg = options(data)
    plan = plan_frame(missing, cfg, alpha)
    if plan is None:
        return image, None
    patch = extract(image, plan, cfg["engine"], stop)
    out = image.copy()
    out.paste(patch, mask=patch.getchannel("A"))
    return out, patch


def portrait(src, preview_size, lm, params, crop, data, stop, alpha=None):
    from photomaster.core.framing import transform_frame

    if not data.get("caf"):
        return crop
    missing = transform_frame(Image.new("L", src.size, 0), preview_size, lm, params, 255)
    result = complete(crop, missing, data, stop, alpha, quick=data.get("preview", False))[0]
    if data.get("preview"):
        data["_has_gap"] = result is not crop
    return result
