"""Source-space raster layers. Only a cropped patch and its matte survive each operation."""

from dataclasses import dataclass, replace

from PIL import Image, ImageChops, ImageEnhance, ImageFilter


@dataclass(frozen=True, eq=False)
class RegionLayer:
    name: str
    box: tuple
    rgb: Image.Image | None  # None for deferred Photoshop batch operations
    mask: Image.Image
    opacity: int = 100
    visible: bool = True

    adjustment: tuple | None = None

    def paint(self, target):
        if self.visible and self.opacity:
            alpha = self.mask
            if self.opacity != 100:
                alpha = alpha.point(lambda v: round(v * self.opacity / 100))
            if self.rgb is None:
                raise ValueError("Lớp này cần Photoshop thực thi.")
            target.paste(self.rgb, self.box, alpha)


@dataclass(frozen=True, eq=False)
class LayerStack:
    identity: tuple
    size: tuple
    layers: tuple = ()

    warp: object = None
    warp_guard: Image.Image | None = None

    extension: Image.Image | None = None

    def subject_mask(self, mask):
        result = self.warp_mask(mask)
        if self.extension is None or result is None:
            return result
        extra = self.extension
        if extra.size != result.size:
            extra = extra.resize(result.size, Image.Resampling.BILINEAR)
        return ImageChops.lighter(result, extra)

    def replay(self, source):
        """Recalculate adjustment pixels in order, retaining raster decals."""
        image = source.copy()
        layers = []
        for layer in self.layers:
            if layer.adjustment:
                x, y, r, b = layer.box
                u, v = max(0, x - 24), max(0, y - 24)
                crop = image.crop((u, v, min(r + 24, image.width), min(b + 24, image.height)))
                rgb = adjust(*layer.adjustment)(crop, (x - u, y - v, r - u, b - v))
                layer = replace(layer, rgb=rgb)
            layer.paint(image)
            layers.append(layer)
        return replace(self, layers=tuple(layers)), image

    def warp_mask(self, mask):
        if self.warp is None or mask is None:
            return mask
        guard = self.warp_guard
        if guard.size != mask.size:
            guard = guard.resize(mask.size)
        return Image.composite(mask, self.warp.apply(mask), guard.point(lambda v: 255 if v else 0))

    def compose(self, source):
        if source.mode != "RGB" or source.size != self.size:
            raise ValueError("Ảnh nguồn khác kích thước hoặc hệ màu.")
        result = source.copy()
        for layer in self.layers:
            layer.paint(result)
        return result

    def add(self, source, selection, name, operation, protected=None, padding=24):
        """operation receives only a disposable context crop and relative edit box."""
        if selection.mode != "L" or selection.size != self.size or source.size != self.size:
            raise ValueError("Sai kích thước vùng chọn.")
        if protected is not None:
            if protected.mode != "L" or protected.size != self.size:
                raise ValueError("Sai vùng bảo vệ.")
            selection = ImageChops.multiply(selection, protected.point(lambda v: 0 if v else 255))
        box = selection.getbbox()
        if not box:
            raise ValueError("Hãy tô vùng cần chỉnh trước.")
        x, y, r, b = box
        u, v = max(0, x - padding), max(0, y - padding)
        context = source.crop((u, v, min(self.size[0], r + padding), min(self.size[1], b + padding)))
        patch = operation(context, (x - u, y - v, r - u, b - v))
        mask = selection.crop(box)
        if patch.size != mask.size or patch.mode not in ("RGB", "RGBA"):
            raise ValueError("Kết quả không khớp vùng chọn.")
        if patch.mode == "RGBA":
            mask = ImageChops.multiply(mask, patch.getchannel("A"))
        if not mask.getbbox():
            raise ValueError("Mẫu nằm ngoài vùng đã tô.")
        layer = RegionLayer(
            name, box, patch.convert("RGB"), mask, adjustment=getattr(operation, "adjustment", None)
        )
        return replace(self, layers=self.layers + (layer,))

    def update(self, index, **changes):
        items = list(self.layers)
        if changes:
            if not 0 <= changes.get("opacity", 100) <= 100:
                raise ValueError("Độ mờ không hợp lệ.")
            items[index] = replace(items[index], **changes)
        else:
            items.pop(index)
        return replace(self, layers=tuple(items))


def adjust(kind, amount, template=None):
    def apply(context, box):
        if kind == "Sao chép vùng":
            return context.crop(box)
        if kind == "Mẫu PNG":
            w, h = box[2] - box[0], box[3] - box[1]
            return template.resize((w, h), Image.Resampling.LANCZOS)
        if kind == "Làm mịn":
            return context.filter(ImageFilter.GaussianBlur(amount / 10)).crop(box)
        patch = context.crop(box)
        if kind == "Độ sáng":
            return ImageEnhance.Brightness(patch).enhance(1 + amount / 100)
        if kind == "Độ bão hòa":
            return ImageEnhance.Color(patch).enhance(1 + amount / 100)
        raise ValueError(kind)

    if kind != "Mẫu PNG":
        apply.adjustment = (kind, amount)
    return apply


def remap_edits(previous, current, stack, masks):
    """Move masks between shoulder warps. Map destination to source then invert the old field."""
    old = previous.warp if previous else None
    new = current.warp if current else None
    if old is new or not (stack or masks[0]):
        return stack, masks
    import numpy as np
    import cv2
    from .portrait_tools import ShoulderWarp

    if old and new and np.array_equal(old.dx, new.dx) and np.array_equal(old.dy, new.dy):
        return stack, masks
    h, w = (old or new).dx.shape
    y, x = np.indices((h, w), dtype=np.float32)

    def effective(group):
        if not group or not group.warp:
            return 0, 0
        valid = np.asarray(group.warp_guard.resize((w, h))) == 0
        return tuple(
            cv2.resize(f, (w, h)) * valid * scale
            for f, scale in (
                (group.warp.dx, w / group.warp.dx.shape[1]),
                (group.warp.dy, h / group.warp.dy.shape[0]),
            )
        )

    dx, dy = effective(current)
    u, v = x + dx, y + dy
    if old:
        ox, oy = effective(previous)
        for _ in range(5):
            dx = u - x - cv2.remap(ox, x + dx, y + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            dy = v - y - cv2.remap(oy, x + dx, y + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    motion = ShoulderWarp(dx, dy)

    # The painted protection area stays fixed in canvas coordinates.
    def move(image):
        out = motion.apply(image)
        if masks[1] is not None:
            out = ImageChops.multiply(out, masks[1].point(lambda v: 0 if v else 255))
        return out

    if stack:
        layers = []
        for layer in stack.layers:
            mask = Image.new("L", stack.size)
            mask.paste(layer.mask, layer.box)
            mask = move(mask)
            box = mask.getbbox()
            if not box:
                raise ValueError("Lớp ra ngoài ảnh sau cân vai. Hãy kiểm tra lại vùng chỉnh.")
            if layer.adjustment:
                rgb = Image.new("RGB", (box[2] - box[0], box[3] - box[1]))
            else:
                canvas = Image.new("RGB", stack.size)
                canvas.paste(layer.rgb, layer.box)
                rgb = motion.apply(canvas).crop(box)
            layers.append(replace(layer, box=box, rgb=rgb, mask=mask.crop(box)))
        stack = replace(stack, layers=tuple(layers))
    return stack, (move(masks[0]) if masks[0] else None, masks[1])
