"""Matte estimation shared by local rendering, quick preview and the Photoshop fallback."""

import os
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def checkpoint(stop):
    if stop():
        raise InterruptedError()


@lru_cache(maxsize=1)
def _session():
    import hashlib
    import onnxruntime as ort
    from .resources import compact

    path = Path(os.getenv("U2NET_HOME") or Path.home() / ".u2net") / "isnet-general-use.onnx"
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(262144), b""):
            digest.update(data)
    if digest.hexdigest() != "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a":
        raise ValueError("Tệp IS-Net không khớp bản isnet-general-use được hỗ trợ.")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2 if compact() else min(4, os.cpu_count() or 2)
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])


def isnet(image):
    model = _session()
    x = np.asarray(image.resize((1024, 1024), Image.Resampling.LANCZOS), dtype=np.float32)
    x /= max(1, float(x.max()))
    x -= np.array([0.485, 0.456, 0.406], np.float32)
    out = model.run(
        [model.get_outputs()[0].name],
        {model.get_inputs()[0].name: np.ascontiguousarray(x.transpose(2, 0, 1)[None])},
    )[0].squeeze()
    if out.ndim != 2 or not np.isfinite(out).all() or np.ptp(out) < 1e-5:
        raise ValueError("IS-Net không nhận ra chủ thể.")
    return cv2.resize((out - out.min()) / np.ptp(out), image.size, interpolation=cv2.INTER_LINEAR)


def support_shirt(primary, second):
    """Recover missing lower torso only where a second mask has connected, solid support."""
    h, w = primary.shape
    if second.shape != primary.shape:
        second = cv2.resize(second, (w, h))
    agree = (primary > 0.8) & (second > 0.9)
    if agree.mean() < 0.12 or (second > 0.5).mean() > 0.96:
        return primary
    y0 = int(h * 0.55)
    solid = (second[y0:] > 0.94).astype(np.uint8)
    _, labels = cv2.connectedComponents(solid)
    counts = np.bincount(labels[agree[y0:]].ravel(), minlength=int(labels.max()) + 1)
    counts[0] = 0
    inside = (counts[labels] > w * h * 0.03).astype(np.uint8)
    r = max(2, round(min(w, h) * 0.012))
    inside = cv2.erode(inside, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
    if ((inside > 0) & (primary[y0:] < 0.3)).sum() > 0.055 * h * w:
        return primary
    weight = cv2.GaussianBlur(inside.astype(np.float32), (0, 0), max(1, r / 2))
    weight *= np.clip((np.arange(h - y0)[:, None]) / (0.1 * h), 0, 1)
    result = primary.copy()
    result[y0:] = np.maximum(primary[y0:], weight * second[y0:])
    return result


def refine(rgb, prob, guided, stop):
    """Local linear regression along the most informative color axis."""
    h, w = rgb.shape[:2]
    p = np.clip(np.asarray(prob, dtype=np.float32), 0, 1)
    if p.shape != (h, w):
        p = cv2.resize(p, (w, h), interpolation=cv2.INTER_LINEAR)
    if not np.isfinite(p).all() or not 0.025 < (p > 0.5).mean() < 0.989:
        raise ValueError("Không xác định được vùng người. Thử chế độ khác hoặc chỉnh lại khung.")
    radius = max(4, round(max(h, w) / 85))
    # Limit intermediate memory. The halo covers both passes of the box filter.
    result = np.empty((h, w), np.uint8)
    step = max(64, 800000 // w)
    for y in range(0, h, step):
        checkpoint(stop)
        lo = max(0, y - 2 * radius)
        end = min(h, y + step)
        hi = min(h, end + 2 * radius)
        base = p[lo:hi]
        edge = base.copy()
        best = np.zeros_like(base)
        k = (2 * radius + 1,) * 2
        mean = cv2.boxFilter(base, -1, k)
        for ch in range(3):
            g = rgb[lo:hi, :, ch].astype(np.float32) / 255
            m = cv2.boxFilter(g, -1, k)
            cov = cv2.boxFilter(g * base, -1, k) - m * mean
            var = cv2.boxFilter(g * g, -1, k) - m * m
            score = cov * cov / (np.maximum(var, 0) + 0.001)
            score = cv2.boxFilter(score, -1, k)
            candidate = guided(g, base, radius, eps=0.001)
            np.copyto(edge, candidate, where=score > best)
            np.maximum(best, score, out=best)
        # Keep high-confidence regions opaque/transparent without filling enclosed holes.
        alpha = np.clip((0.82 * edge + 0.18 * base - 0.055) / 0.89, 0, 1)
        result[y:end] = (alpha[y - lo : end - lo] * 255 + 0.5).astype(np.uint8)
    return Image.fromarray(result)


def estimate(image, segment, guided, stop, engine, studio=True):
    checkpoint(stop)
    sz = image.size
    # Bound filter memory for unusually large prints.
    work = image.copy() if max(sz) > 2800 else image
    if work is not image:
        work.thumbnail((2800, 2800), Image.Resampling.LANCZOS)
    rgb = np.asarray(work)
    if engine in (2, 3):
        from . import matting

        if engine == 3 and not matting.location().exists():
            return estimate(image, segment, guided, stop, 0, studio)
        try:
            p = matting.predict(rgb)
            if engine == 3 and not 0.025 < (p > 0.5).mean() < 0.989:
                raise ValueError("MODNet không rõ chủ thể")
            if engine == 3:
                checkpoint(stop)
                p = support_shirt(p, segment(rgb))
        except InterruptedError:
            raise
        except Exception:
            if engine != 3:
                raise
            return estimate(image, segment, guided, stop, 0, studio)
    elif engine == 1:
        p = isnet(work)
    else:
        p = segment(rgb)
        checkpoint(stop)
        # Average two orientations to reduce asymmetric edge errors.
        mirror = segment(np.ascontiguousarray(rgb[:, ::-1]))
        p = (p + mirror[:, ::-1]) * 0.5
    checkpoint(stop)
    matte = refine(rgb, p, guided, stop)
    if studio:
        matte = studio_edges(rgb, matte, stop)
    return matte if matte.size == sz else matte.resize(sz, Image.Resampling.BILINEAR)


def studio_edges(rgb, matte, stop):
    """Only refine a uniform backdrop visible on both sides of the portrait."""
    h, w = rgb.shape[:2]
    if min(w, h) < 80:
        return matte
    a = np.asarray(matte)
    y = slice(h // 16, h // 2)
    band = max(6, w // 8)
    samples = []
    for side in (slice(0, band), slice(w - band, w)):
        vals = rgb[y, side][a[y, side] < 16]
        if len(vals) < band * h * 0.18:
            return matte
        samples.append(vals[:: max(1, len(vals) // 16000)].astype(np.float32))
    bg = np.median(np.concatenate(samples), axis=0)
    # A broad colour key would erase clothing. Accept only a tightly clustered background.
    spread = max(np.percentile(np.max(np.abs(s - bg), axis=1), 80) for s in samples)
    if spread > 10:
        return matte
    tol = np.clip(spread * 1.35 + 2, 4, 12)
    dist = np.zeros((h, w), np.float32)
    for i in range(3):
        np.maximum(dist, np.abs(rgb[:, :, i].astype(np.float32) - bg[i]), out=dist)
    checkpoint(stop)
    dist = cv2.GaussianBlur(dist, (3, 3), 0.65)
    # Grow only from the sides and never through the confident foreground.
    candidate = ((dist <= tol + 1.5) & (a < 248)).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, connectivity=4)
    take = np.zeros(len(stats), bool)
    for side in (slice(0, band), slice(w - band, w)):
        ids, counts = np.unique(labels[y, side], return_counts=True)
        take[ids[counts > band * h * 0.035]] = True
    take[0] = False
    outside = take[labels]
    if outside.mean() < 0.06:
        return matte
    del labels, candidate
    checkpoint(stop)
    # Correct the soft band only near the confirmed background. Protect face and shirt interiors.
    r = max(2, min(44, round(min(w, h) * 0.031)))
    near = cv2.dilate(outside.astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)).astype(bool)
    alpha = a.astype(np.float32) / 255
    edge = np.clip((dist - tol) / (tol + 5), 0, 1)
    alpha[outside] = np.minimum(alpha[outside], edge[outside])
    inside = near & ~outside & (alpha > 0.22)
    alpha[inside] = np.maximum(
        alpha[inside], edge[inside] * np.clip((alpha[inside] - 0.22) / 0.32, 0, 1)
    )
    # Tighten remaining low-confidence fringe without hard-thresholding strands.
    alpha[near] = np.clip((alpha[near] - 0.04) / 0.93, 0, 1)
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0.56)
    return Image.fromarray((alpha * 255 + 0.5).astype(np.uint8))


def repair_holes(mask, lm, preview_size, regions=None):
    """Only repair small enclosed voids well inside a known face, neck or shirt."""
    if mask is None or not lm or "chin_y" not in lm:
        return mask
    w, h = mask.size
    scale = min(1.0, 1200 / max(w, h))
    W, H = max(1, round(w * scale)), max(1, round(h * scale))
    arr = np.asarray(mask.resize((W, H), Image.Resampling.BILINEAR))
    sx, sy = W / preview_size[0], H / preview_size[1]
    span = (lm["rx"] - lm["lx"]) * sx
    if span < 12:
        return mask
    cx = (lm["lx"] + lm["rx"]) * 0.5 * sx
    cy = (lm["ly"] + lm["ry"]) * 0.5 * sy
    chin = lm["chin_y"] * sy
    if chin <= cy:
        return mask
    y, x = np.ogrid[:H, :W]
    safe = ((x - cx) / (0.68 * span)) ** 2 + (
        (y - (cy + 0.25 * (chin - cy))) / (0.62 * (chin - cy))
    ) ** 2 < 1
    if regions is not None:
        for key in ("face", "neck", "clothes"):
            part = regions.masks.get(key)
            if part is not None:
                confident = cv2.resize(part, (W, H)) > 210
                safe |= cv2.erode(confident.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
        hair = regions.masks.get("hair")
        if hair is not None:
            safe &= cv2.resize(hair, (W, H)) < 40
    n, labels, stats, _ = cv2.connectedComponentsWithStats((arr < 155).astype("uint8"), connectivity=8)
    allowed = np.ones(n, dtype=bool)
    allowed[0] = False
    allowed[np.unique(labels[~safe])] = False
    a, b, c, d, area = stats.T
    allowed &= (
        (a > 1)
        & (b > 1)
        & (a + c < W - 1)
        & (b + d < H - 1)
        & (area < 0.035 * span**2)
        & (np.maximum(c, d) < 0.27 * span)
    )
    if not allowed.any():
        return mask
    from PIL import ImageChops

    patch = Image.fromarray(allowed[labels].astype(np.uint8) * 255).resize(
        (w, h), Image.Resampling.BILINEAR
    )
    return ImageChops.lighter(mask, patch)


def clean_spill(rgb, alpha, stop):
    h, w = alpha.shape
    sides = []
    for band in (slice(0, w // 9), slice(w - w // 9, w)):
        sl = (slice(h // 16, h // 2, 3), band)
        samples = rgb[sl][alpha[sl] < 8]
        if len(samples) < max(30, alpha[sl].size // 3):
            return None
        sides.append(samples[:: max(1, len(samples) // 5000)])
    samples = np.concatenate(sides).astype("float32")
    bg = np.median(samples, axis=0)
    if np.percentile(np.max(abs(samples - bg), axis=1), 90) > 12:
        return None
    out = None
    for y in range(0, h, 256):
        checkpoint(stop)
        a = alpha[y : y + 256]
        edge = (a > 20) & (a < 242)
        if not edge.any():
            continue
        pix = rgb[y : y + 256][edge].astype("float32")
        opacity = a[edge, None].astype("float32") / 255
        # Limit colour displacement to avoid saturated edges on similar clothing.
        delta = np.clip((pix - bg) * (1 - opacity) / np.maximum(opacity, 0.3), -28, 28)
        if out is None:
            out = rgb.copy()
        out[y : y + 256][edge] = np.clip(pix + 0.65 * delta + 0.5, 0, 255).astype("uint8")
    return out
