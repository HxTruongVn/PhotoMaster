"""Non-destructive sidecars. Only raw planes and JSON, never executable objects."""

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from PIL import Image
from .layers import LayerStack, RegionLayer
from .portrait_tools import Recipe, ShoulderWarp


def fingerprint(src):
    h = hashlib.sha256()
    for y in range(0, src.height, 128):
        h.update(src.crop((0, y, src.width, min(y + 128, src.height))).tobytes())
    return h.hexdigest()


def save(path, src, state):
    path = Path(path)
    if path.suffix.lower() != ".pmproj":
        raise ValueError("Cần đuôi .pmproj")
    controls, recipe, auto, manual, regions, edited = state
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        with ZipFile(tmp, "w", compression=ZIP_DEFLATED, compresslevel=1) as z:

            def plane(key, image):
                if image is None:
                    return False
                z.writestr(key, image.tobytes())
                return True

            def pack(prefix, stack):
                if stack is None:
                    return None
                layers = []
                for i, item in enumerate(stack.layers):
                    key = prefix + str(i)
                    plane(key + "rgb", item.rgb)
                    plane(key + "mask", item.mask)
                    layers.append([item.name, item.box, item.opacity, item.visible, item.adjustment])
                shape = None
                if stack.warp:
                    shape = stack.warp.dx.shape
                    for name in ("dx", "dy"):
                        plane(prefix + name, getattr(stack.warp, name).astype("<f4"))
                return dict(
                    layers=layers,
                    shape=shape,
                    guard=plane(prefix + "guard", stack.warp_guard),
                    extra=plane(prefix + "extra", stack.extension),
                )

            doc = dict(
                version=1,
                size=src.size,
                digest=fingerprint(src),
                controls=controls,
                recipe=asdict(recipe),
                auto=pack("a", auto),
                manual=pack("m", manual),
                selection=plane("sel", regions[0]),
                protection=plane("protect", regions[1]),
                edited=plane("edit", edited[1] if edited else None),
            )
            z.writestr("project.json", json.dumps(doc, ensure_ascii=False).encode())
            validate_archive(z)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def validate_archive(z):
    if (
        len(z.namelist()) > 600
        or sum(f.file_size for f in z.infolist()) > 1024**3
        or z.getinfo("project.json").file_size > 262144
    ):
        raise ValueError("Dự án vượt giới hạn lưu trữ.")


def load(path, src, key):
    with ZipFile(path) as z:
        validate_archive(z)
        d = json.loads(z.read("project.json"))
        if d["version"] != 1 or d["size"] != list(src.size) or d["digest"] != fingerprint(src):
            raise ValueError("Ảnh gốc khác dự án. Hãy mở đúng phiên bản ảnh.")

        def raw(name, n):
            if z.getinfo(name).file_size != n:
                raise ValueError("Sai kích thước lớp")
            return z.read(name)

        def image(name, enabled=True, size=src.size, mode="L"):
            if enabled:
                return Image.frombytes(mode, size, raw(name, size[0] * size[1] * len(mode)))

        def unpack(prefix, data):
            if data is None:
                return None
            items = []
            for i, (name, box, opacity, visible, op) in enumerate(data["layers"]):
                x, y, r, b = box
                if not (
                    0 <= x < r <= src.width
                    and 0 <= y < b <= src.height
                    and 0 <= opacity <= 100
                    and isinstance(name, str)
                    and type(visible) == bool
                ):
                    raise ValueError("Lớp không hợp lệ")
                if op is not None and (
                    len(op) != 2
                    or op[0] not in ("Sao chép vùng", "Làm mịn", "Độ sáng", "Độ bão hòa")
                    or not -100 <= op[1] <= 100
                ):
                    raise ValueError("Hiệu ứng không hợp lệ")
                k = prefix + str(i)
                size = (r - x, b - y)
                items.append(
                    RegionLayer(
                        name,
                        tuple(box),
                        image(k + "rgb", True, size, "RGB"),
                        image(k + "mask", True, size),
                        opacity,
                        visible,
                        tuple(op) if op else None,
                    )
                )
            warp = None
            if data["shape"]:
                h, w = data["shape"]
                if not (0 < h <= 2048 and 0 < w <= 2048 and data["guard"]):
                    raise ValueError("Sai lưới vai")
                fields = [
                    np.frombuffer(raw(prefix + n, h * w * 4), dtype="<f4").reshape(h, w)
                    for n in ("dx", "dy")
                ]
                if not all(np.isfinite(a).all() and np.max(abs(a)) <= 2048 for a in fields):
                    raise ValueError("Sai độ dịch")
                warp = ShoulderWarp(*fields)
            return LayerStack(
                key,
                src.size,
                tuple(items),
                warp,
                image(prefix + "guard", data["guard"]),
                image(prefix + "extra", data["extra"]),
            )

        edited = (key, np.array(image("edit"))) if d["edited"] else None
        controls = tuple(d["controls"])
        controls = (*controls[:-3], tuple(controls[-3]), *controls[-2:])
        if not all(type(v) is int and abs(v) <= 10000 for v in controls[:-3]) or not all(
            type(v) is bool for v in controls[-2:]
        ):
            raise ValueError("Thông số dự án không hợp lệ")
        return (
            controls,
            Recipe(**d["recipe"]),
            unpack("a", d["auto"]),
            unpack("m", d["manual"]),
            (image("sel", d["selection"]), image("protect", d["protection"])),
            edited,
        )
