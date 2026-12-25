"""Read native Photoshop selection, retain fine alpha, correct uniform background spill."""

import cv2
import numpy as np
from PIL import Image

from photomaster.core.segmentation import checkpoint, estimate, studio_edges


def valid(alpha, eyes):
    h, w = alpha.shape
    return 0.01 < cv2.countNonZero((alpha > 127).astype("uint8")) / alpha.size < 0.995 and all(
        0 <= x < 1 and 0 <= y < 1 and alpha[int(y * h), int(x * w)] >= 128 for x, y in eyes
    )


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


def prepare(rgb, eyes, path, correction, meta, refine, segment, guided, stop):
    h, w = rgb.shape[:2]
    alpha = None
    if meta:
        x, y, mw, mh = (meta[k] for k in ("x", "y", "w", "h"))
        if 0 <= x < x + mw <= w and 0 <= y < y + mh <= h and path.stat().st_size == mw * mh:
            alpha = np.zeros((h, w), np.uint8)
            alpha[y : y + mh, x : x + mw] = np.frombuffer(path.read_bytes(), np.uint8).reshape(mh, mw)
    native = alpha is not None and valid(alpha, eyes)
    if not native:
        mask = estimate(Image.fromarray(rgb), segment, guided, stop, 0, False)
        alpha = np.asarray(mask)
        if not valid(alpha, eyes):
            raise ValueError("Mặt nạ không giữ đủ vùng mắt. Kiểm tra ảnh hoặc tắt tách nền.")
    if refine:
        # Keep high-resolution hair. Apply only the difference estimated at working size.
        scale = min(1, 2400 / max(h, w))
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        small = cv2.resize(alpha, size, interpolation=cv2.INTER_AREA)
        guide = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
        matte = studio_edges(guide, Image.fromarray(small), stop)
        diff = np.asarray(matte, dtype=np.int16) - small
        if native:
            # Use local luminance to align only uncertain hair edges above eye level.
            end = min(size[1], round(max(y for x, y in eyes) * size[1]))
            if end >= 16 and size[0] >= 16:
                gray = cv2.cvtColor(guide[:end], cv2.COLOR_RGB2GRAY).astype("float32") / 255
                a = small[:end].astype("float32") / 255
                local = guided(gray, a, max(2, round(size[0] / 550)), eps=0.0008)
                adjust = np.clip((local - a) * 64, -12, 12).round().astype("int16")
                diff[:end] += adjust
        checkpoint(stop)
        delta = cv2.resize(diff, (w, h))
        edge = (alpha > 0) & (alpha < 255)
        if not alpha.flags.writeable:
            alpha = alpha.copy()
        alpha[edge] = np.clip(alpha[edge].astype("int16") + delta[edge], 0, 255)
        del delta, edge
        corrected = clean_spill(rgb, alpha, stop)
        if corrected is not None:
            correction.write_bytes(memoryview(corrected))
    if not valid(alpha, eyes):
        raise ValueError("Mặt nạ sau tinh chỉnh không hợp lệ.")
    path.write_bytes(memoryview(np.ascontiguousarray(alpha)))
    return native
