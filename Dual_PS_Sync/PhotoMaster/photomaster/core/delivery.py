"""Optional size-limited JPEG derived from an exported portrait."""

from io import BytesIO
from pathlib import Path
from .image_normalizer import SRGB, read_rgb


def checkpoint(stop):
    if stop():
        raise InterruptedError()


def encode_limited(image, kb, floor, dpi, stop):
    best = None
    lo, hi = floor, 98
    while lo <= hi:
        checkpoint(stop)
        quality = (lo + hi) // 2
        out = BytesIO()
        image.save(
            out,
            format="JPEG",
            quality=quality,
            optimize=True,
            dpi=(dpi, dpi),
            icc_profile=SRGB.tobytes(),
        )
        if out.tell() <= kb * 1024:
            best = out.getvalue()
            lo = quality + 1
        else:
            hi = quality - 1
    if best is None:
        raise ValueError(
            f"Không đạt ≤ {kb} KB ở chất lượng tối thiểu {floor}. Tăng giới hạn KB hoặc giảm kích thước."
        )
    return best


def additional(data, dest, stop, image=None):
    if not data.get("kb"):
        return
    dest = Path(dest)
    path = dest.parent / "Digital" / dest.name
    temp = path.with_suffix(".part")
    try:
        if image is None:
            image = read_rgb(dest)
        payload = encode_limited(image, data["kb"], data["floor"], data["target_dpi"], stop)
        path.parent.mkdir(exist_ok=True)
        try:
            temp.write_bytes(payload)
            checkpoint(stop)
            from .image_io import publish

            publish(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    except InterruptedError:
        raise
    except (ValueError, OSError) as exc:
        raise ValueError(f"Đã lưu {dest.name}. Lỗi bản phụ · {exc}") from exc
