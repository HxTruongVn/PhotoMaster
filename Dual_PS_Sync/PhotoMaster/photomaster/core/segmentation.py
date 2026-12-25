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
    # No implicit network download. rembg may validate its local checkpoint.
    name = "isnet-general-use"
    path = Path(os.getenv("U2NET_HOME") or (Path.home() / ".u2net")) / (name + ".onnx")
    if not path.is_file():
        raise FileNotFoundError(f"Chưa có {path}. Chọn Chân dung hoặc cài IS-Net theo hướng dẫn.")
    try:
        from rembg import new_session
    except ImportError as exc:
        raise RuntimeError("Cần rembg và onnxruntime cho IS-Net. Có thể dùng Chân dung.") from exc
    return new_session(name, providers=["CPUExecutionProvider"])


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
    if engine == 1:
        masks = _session().predict(work)
        if not masks:
            raise ValueError("IS-Net không trả về mặt nạ")
        p = np.asarray(masks[0].convert("L"), np.float32) / 255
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
