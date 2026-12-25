"""Validation at backend boundaries, independent of Qt."""

from .presets import SPEC_DEFAULT, resolve_preset, try_parse_size


def validate_output(data, *, photoshop=False):
    choice = data["choice"].strip()
    dpi = data["target_dpi"]
    if not 1 <= dpi <= (2400 if photoshop else 65535):
        raise ValueError("DPI ngoài giới hạn của chế độ xuất.")
    if choice not in {k.strip() for k in SPEC_DEFAULT} and not try_parse_size(choice, dpi):
        raise ValueError("Chọn một preset hoặc nhập kích thước như 4x6.")
    spec = resolve_preset(choice, dpi)
    shape = (spec["w"], spec["h"])
    minimum = 20 if photoshop else 1
    if min(shape) < minimum or max(shape) > 16000 or shape[0] * shape[1] > 24000000:
        raise ValueError(f"Kích thước ảnh phải từ {minimum} đến 16.000 px mỗi cạnh và tối đa 24 MP.")
    return spec
