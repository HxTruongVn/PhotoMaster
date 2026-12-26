"""Translate image-space edits to UXP instructions. Native adjustments never send RGB."""

from pathlib import Path

NATIVE = {"Độ sáng": "exposureCurve", "Độ bão hòa": "saturation", "Làm mịn": "blur"}


def export(stack, folder):
    result = []
    for i, layer in enumerate(stack.layers):
        rgb = Path(folder) / f"region{i}.rgb"
        mask = rgb.with_suffix(".alpha")
        mask.write_bytes(layer.mask.tobytes())
        x, y, r, b = layer.box
        item = dict(
            name=layer.name,
            left=x,
            top=y,
            width=r - x,
            height=b - y,
            alpha=str(mask),
            opacity=layer.opacity,
            visible=layer.visible,
        )
        if i == 0 and stack.warp is not None and layer.name == "Cân vai":
            import numpy as np

            path = rgb.with_suffix(".warp")
            field = np.stack([stack.warp.dx, stack.warp.dy], axis=-1).astype("<f4")
            h, w = field.shape[:2]
            path.write_bytes(field.tobytes())
            item.update(operation="shoulderWarp", grid=str(path), gridWidth=w, gridHeight=h)
        elif layer.adjustment and layer.adjustment[0] in NATIVE:
            kind, value = layer.adjustment
            if type(value) is not int or not -100 <= value <= 100:
                raise ValueError("Sai mức chỉnh vùng")
            item.update(operation=NATIVE[kind], amount=value)
        else:
            # Positioned PNG, region copies and legacy raster layers.
            rgb.write_bytes(layer.rgb.tobytes())
            item.update(rgb=str(rgb))
        result.append(item)
    return result
