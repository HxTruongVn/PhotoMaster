"""CAF engines operate on an RGB frame and binary mask only."""

import numpy as np
import cv2
from PIL import Image

ENGINES = {
    "telea": "OpenCV · Telea",
    "patch": "PatchMatch · Họa tiết",
    "lama": "Big-LaMa · ONNX",
    "photoshop": "Photoshop · Content-Aware Fill",
}


def patchmatch(rgb, hole, stop):
    """Approximate nearest-neighbour field with propagation and shrinking random search."""
    h, w = hole.shape
    rng = np.random.default_rng(160826)
    # Seed the target patches with a mirrored estimate. Donors are always known pixels.
    _, labels = cv2.distanceTransformWithLabels(hole, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    yy, xx = np.where(hole == 0)
    if not len(xx):
        raise ValueError("Thiếu ảnh nguồn cho PatchMatch.")
    y, x = np.where(hole != 0)
    if not len(x):
        return rgb.copy()
    idx = labels[y, x] - 1
    ry = np.clip(2 * yy[idx] - y, 0, h - 1)
    rx = np.clip(2 * xx[idx] - x, 0, w - 1)
    bad = hole[ry, rx] != 0
    ry[bad], rx[bad] = yy[idx[bad]], xx[idx[bad]]
    work = rgb.copy()
    work[y, x] = rgb[ry, rx]
    valid = cv2.erode((hole == 0).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    if not valid.any():
        valid = hole == 0
    vy, vx = np.where(valid)
    z = rng.integers(len(vx), size=len(x))
    bad = ~valid[ry, rx]
    ry[bad], rx[bad] = vy[z[bad]], vx[z[bad]]
    oy, ox = np.indices((h, w), dtype=np.int32)
    oy[y, x], ox[y, x] = ry, rx
    for direction in (1, -1, 1, -1):
        if stop():
            raise InterruptedError()
        # Compare patch centre, mean and texture at two scales.
        f = np.concatenate(
            (
                work,
                cv2.blur(work, (3, 3)),
                cv2.blur(work, (5, 5)),
                cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)[..., None],
            ),
            axis=2,
        ).astype(np.float32)
        target = f[y, x]

        def score(a, b):
            return np.square(f[a, b] - target).sum(axis=1)

        best = score(oy[y, x], ox[y, x])

        def propose(a, b):
            a = np.clip(a, 0, h - 1)
            b = np.clip(b, 0, w - 1)
            cost = score(a, b)
            use = valid[a, b] & (cost < best)
            oy[y[use], x[use]] = a[use]
            ox[y[use], x[use]] = b[use]
            best[use] = cost[use]

        for distance in (1, 2, 4, 8):
            for dy, dx in ((direction * distance, 0), (0, direction * distance)):
                u, v = np.clip(y - dy, 0, h - 1), np.clip(x - dx, 0, w - 1)
                propose(oy[u, v] + dy, ox[u, v] + dx)
        r = max(h, w)
        while r:
            if stop():
                raise InterruptedError()
            propose(
                oy[y, x] + rng.integers(-r, r + 1, len(x)), ox[y, x] + rng.integers(-r, r + 1, len(x))
            )
            r //= 2
        work[y, x] = rgb[oy[y, x], ox[y, x]]
    return work


def fill(image, mask, engine, stop):
    if engine == "lama":
        from .lama import predict

        return predict(image, mask, stop)
    if engine not in ("patch", "telea"):
        raise ValueError("Bộ xử lý CAF không hợp lệ.")
    # Bound CPU time on large canvas extensions.
    small = image.copy()
    limit = 640 if engine == "patch" else 2048
    small.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    m = cv2.resize(np.asarray(mask), small.size, interpolation=cv2.INTER_AREA)
    m = (m > 0).astype(np.uint8) * 255
    if np.all(m):
        raise ValueError("Vùng nguồn quá nhỏ.")
    rgb = np.asarray(small)
    if engine == "patch":
        out = patchmatch(rgb, m, stop)
    else:
        out = cv2.inpaint(rgb, m, 3, cv2.INPAINT_TELEA)
    return Image.fromarray(out).resize(image.size, Image.Resampling.BICUBIC)
