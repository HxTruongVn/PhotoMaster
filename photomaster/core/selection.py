"""Selection operations on source-space uint8 masks. Never edit source pixels."""

import cv2
import numpy as np


def combine(previous, incoming, operation):
    if previous.shape != incoming.shape:
        raise ValueError("Sai kích thước vùng chọn.")
    if operation == "new":
        return incoming
    if operation == "add":
        return np.maximum(previous, incoming)
    if operation == "subtract":
        return np.minimum(previous, 255 - incoming)
    if operation == "intersect":
        return np.minimum(previous, incoming)
    raise ValueError(operation)


def contiguous(rgb, points, tolerance, quick=False):
    """Wand uses one fixed RGB range. Quick unions connected ranges along a stroke."""
    h, w = rgb.shape[:2]
    factor = min(1, 1280 / max(h, w)) if quick else 1
    if factor < 1:
        rgb = cv2.resize(
            rgb, (max(1, round(w * factor)), max(1, round(h * factor))), interpolation=cv2.INTER_AREA
        )
    hh, ww = rgb.shape[:2]
    mask = np.zeros((hh + 2, ww + 2), np.uint8)
    delta = (int(tolerance),) * 3
    flags = 4 | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
    # MASK_ONLY still needs a writable input argument on some OpenCV builds.
    if not rgb.flags.writeable:
        rgb = rgb.copy()
    seeds = np.asarray(points, dtype=np.float64)
    if quick:
        seeds = seeds * [ww / w, hh / h]
        # Resample by path length so fast mouse motions also mark intermediate colors.
        distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(seeds, axis=0), axis=1))]
        steps = np.linspace(0, distances[-1], min(256, int(distances[-1]) + 2))
        seeds = np.column_stack([np.interp(steps, distances, a) for a in seeds.T])
    for x, y in seeds.astype(int):
        if 0 <= x < ww and 0 <= y < hh and not mask[y + 1, x + 1]:
            cv2.floodFill(rgb, mask, (int(x), int(y)), (0, 0, 0), delta, delta, flags)
    result = mask[1:-1, 1:-1]
    if quick:
        result = cv2.morphologyEx(result, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        if factor < 1:
            result = cv2.resize(result, (w, h), interpolation=cv2.INTER_LINEAR)
    return result


def refine(mask, action, radius):
    size = 2 * radius + 1
    if action == "smooth":
        return cv2.medianBlur(mask, size)
    if action == "feather":
        return cv2.GaussianBlur(mask, (size, size), 0)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
    return (cv2.dilate if action == "expand" else cv2.erode)(mask, kernel)
