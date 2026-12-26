"""One portrait analysis drives the geometry, wardrobe and colour layers."""

from dataclasses import dataclass, replace
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageChops
from .body_regions import checkpoint
from .portrait_rules import decide, load_rules
from .layers import LayerStack, RegionLayer

LIMITS = {
    "balance": (0, 100),
    "trim": (-8, 8),
    "width": (-12, 12),
    "light": (-40, 40),
    "saturation": (-100, 100),
    "hair": (-40, 40),
    "shirt": (-100, 100),
    "scale": (-25, 25),
    "margin": (0, 15),
    "height": (-20, 20),
}


@dataclass(frozen=True)
class Recipe:
    balance: int = 0
    trim: int = 0
    width: int = 0
    light: int = 0
    saturation: int = 0
    hair: int = 0
    shirt: int = 0
    garment: str = ""
    scale: int = 0
    height: int = 0

    margin: int = 4
    auto: tuple = ()

    def __post_init__(self):
        if not isinstance(self.auto, (tuple, list)) or any(
            a not in ("balance", "light", "saturation", "hair") for a in self.auto
        ):
            raise ValueError("Sai chế độ tự động.")
        object.__setattr__(self, "auto", tuple(self.auto))
        for name, (lo, hi) in LIMITS.items():
            value = getattr(self, name)
            if type(value) != int or not lo <= value <= hi:
                raise ValueError("Thông số ngoài giới hạn.")
        if not isinstance(self.garment, str):
            raise ValueError("Sai tên mẫu áo.")

    @property
    def geometry(self):
        return bool(self.balance or self.width or self.trim)

    @property
    def active(self):
        return bool(
            self.auto
            or self.geometry
            or self.light
            or self.saturation
            or self.hair
            or self.shirt
            or self.garment
        )


def load_garment(path):
    if not path:
        return None
    with Image.open(path, formats=["PNG"]) as image:
        if image.width * image.height > 32_000_000:
            raise ValueError("Mẫu áo vượt 32 MP.")
        rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    box = alpha.getbbox()
    if not box or alpha.getextrema()[0] != 0:
        raise ValueError("Dùng mẫu áo PNG tách nền trong suốt.")
    return rgba.crop(box)


@dataclass
class ShoulderWarp:
    dx: np.ndarray
    dy: np.ndarray

    def apply(self, image):
        # Inverse displacement in analysis pixels. Bound memory for large originals.
        h, w = self.dx.shape
        W, H = image.size
        result = image.copy()
        xx = np.arange(W, dtype=np.float32)[None, :]
        sx = (xx + 0.5) * w / W - 0.5
        for top in range(0, H, 192):
            checkpoint()
            end = min(H, top + 192)
            yy = np.arange(top, end, dtype=np.float32)[:, None]
            u, v = np.broadcast_arrays(sx, (yy + 0.5) * h / H - 0.5)

            def field(a):
                return cv2.remap(a, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

            mx = xx + field(self.dx) * (W / w)
            my = yy + field(self.dy) * (H / h)
            if np.all(mx == xx) and np.all(my == yy):
                continue
            start = max(0, int(my.min()) - 2)
            bottom = min(H, int(my.max()) + 3)
            tile = np.asarray(image.crop((0, start, W, bottom)))
            dst = cv2.remap(tile, mx, my - start, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            result.paste(Image.fromarray(dst), (0, top))
        return result


def shoulder_measurement(regions, lm):
    """Compare matching points on the visible shirt outline, excluding collar and hair."""
    (lx, ly, _), (rx, ry, _) = regions.shoulders
    span = rx - lx
    slope = (lm["ry"] - lm["ly"]) / max(1, lm["rx"] - lm["lx"])
    fallback = ((ry - ly) - slope * span, "khớp vai")
    bg = regions.masks.get("background")
    if bg is None:
        return fallback
    shirt = regions.masks["clothes"] >= 100
    h, w = shirt.shape
    center = round((lm["lx"] + lm["rx"]) / 2)
    radii = np.arange(max(1, round(0.32 * span)), min(round(0.53 * span), center + 1, w - center))
    if len(radii) < 6:
        return fallback
    left, right = center - radii, center + radii
    edge = shirt.argmax(axis=0)
    pad = max(2, round(0.022 * span))

    def valid(cols):
        rows = edge[cols]
        return (
            (rows > max(pad, lm["chin_y"] - 0.23 * span))
            & (rows < h - pad)
            & (bg[np.maximum(rows - pad, 0), cols] > 80)
            & shirt[np.minimum(rows + pad, h - 1), cols]
        )

    ok = valid(left) & valid(right)
    if ok.sum() < max(6, len(radii) * 0.42):
        return fallback
    residual = (edge[right] - edge[left] - 2 * slope * radii)[ok]
    delta = float(np.median(residual))
    if np.median(abs(residual - delta)) > max(3, 0.028 * span):
        return fallback
    return delta, "viền áo"


def correction(regions, lm, recipe, rules=None):
    policy = (rules or load_rules())["balance"]
    span = regions.shoulders[1][0] - regions.shoulders[0][0]
    delta, method = shoulder_measurement(regions, lm)
    if recipe.balance and abs(delta) > policy["reject_above_span_pct"] * span / 100:
        raise ValueError("Vai nghiêng quá nhiều, cần kiểm tra.")
    if abs(delta) < policy["ignore_below_px"]:
        delta = 0
    shift = delta * recipe.balance / 200 + span * recipe.trim / 200
    limit = policy["max_move_per_side_pct"] * span / 100
    return float(np.clip(shift, -limit, limit)), method


def displacement(regions, lm, recipe, motion=None):
    (lx, ly, _), (rx, ry, _) = regions.shoulders
    span = rx - lx
    offset, method = motion or correction(regions, lm, recipe)
    h, w = regions.masks["clothes"].shape
    y, x = np.ogrid[:h, :w]
    cloth = (regions.masks["clothes"] > 0).astype(np.uint8)
    distance = cv2.distanceTransform(1 - cloth, cv2.DIST_L2, 3)
    allowed = np.clip((0.17 * span - distance) / max(1, 0.085 * span), 0, 1)
    allowed = allowed * allowed * (3 - 2 * allowed)
    protect = regions.masks["protect"]
    allowed *= np.clip(
        cv2.distanceTransform((protect == 0).astype(np.uint8), cv2.DIST_L2, 3) / max(2, 0.06 * span),
        0,
        1,
    )
    dx = np.zeros((h, w), np.float32)
    dy = dx.copy()
    for sign, a, b in [(-1, lx, ly), (1, rx, ry)]:
        move_x = sign * recipe.width * span / 200
        move_y = -sign * offset
        radius = np.hypot((x - a - move_x) / (0.47 * span), (y - b - move_y) / (0.62 * span))
        t = np.clip((1 - radius) / 0.86, 0, 1)
        weight = t * t * (3 - 2 * t) * allowed
        dx -= move_x * weight
        if method == "viền áo":
            # Keep full motion from the upper outline through the seam.
            # Taper at the neck and below the shoulder to avoid shifting the torso.
            mid = (lm["lx"] + lm["rx"]) / 2

            def smooth(t):
                t = np.clip(t, 0, 1)
                return t * t * (3 - 2 * t)

            side = smooth((sign * (x - mid) / span - 0.16) / 0.16)
            falloff = smooth((0.78 - np.abs(y - b - move_y) / span) / 0.40)
            weight = side * falloff * allowed
        dy -= move_y * weight
    # Do not drag protected pixels into the garment.
    yy, xx = np.indices((h, w), dtype=np.float32)
    blocked = cv2.remap(protect, xx + dx, yy + dy, cv2.INTER_LINEAR) > 0
    dx[blocked] = dy[blocked] = 0
    return ShoulderWarp(dx, dy)


def fit_garment(garment, regions, lm, size, recipe):
    (a, b, _), (c, d, _) = regions.shoulders
    h, w = regions.masks["neck"].shape
    ys, xs = np.nonzero(regions.masks["neck"])
    cx = float(np.median(xs)) if len(xs) else (lm["lx"] + lm["rx"]) / 2
    span = c - a
    if not a < cx < c:
        raise ValueError("Mốc cổ ngoài hai vai.")
    top = lm["chin_y"] + recipe.height * span / 100
    if len(ys):
        top += max(0, float(np.percentile(ys, 70)) - lm["chin_y"]) * 0.45
    shift, _ = correction(regions, lm, recipe)
    delta, _ = shoulder_measurement(regions, lm)
    eye = (lm["ry"] - lm["ly"]) / max(1, lm["rx"] - lm["lx"])
    slope = eye + (delta - 2 * shift) / span
    W, H = size
    scale = (1 + recipe.scale / 100) * (1 + recipe.width / 100)
    # Piecewise horizontal fit around the collar, preserving its centre.
    left = max(0.32 * span, cx - a) * 1.38 * scale
    right = max(0.32 * span, c - cx) * 1.38 * scale
    height = max(h - top, span * 0.5) * 1.05
    src = garment.convert("RGBa")
    parts = []
    for start, end, half in (
        (0, round(cx * W / w), left),
        (round(cx * W / w), W, right),
    ):
        if end <= start:
            continue
        k = garment.width / (2 * half)
        v = garment.height / height
        parts.append(
            (
                (start, 0, end, H),
                (
                    k * w / W,
                    0,
                    garment.width / 2 - k * cx,
                    -v * slope * w / W,
                    v * h / H,
                    v * (slope * cx - top),
                ),
            )
        )
    result = Image.new("RGBa", size)
    for box, coef in parts:
        x0, _, x1, _ = box
        p, q, r, s, t, u = coef
        tile = src.transform(
            (x1 - x0, H),
            Image.Transform.AFFINE,
            (p, q, r + p * x0, s, t, u + s * x0),
            Image.Resampling.BILINEAR,
        )
        result.paste(tile, (x0, 0))
    return result.convert("RGBA")


def resolve(recipe, source, regions, rules=None):
    if not recipe.auto:
        return recipe
    return decide(recipe, source, regions, rules or load_rules()).recipe


def plan_edits(source, regions, lm, recipe, rules=None):
    rules = rules or load_rules()
    plan = decide(recipe, source, regions, rules)
    recipe = plan.recipe
    if (recipe.geometry or recipe.garment) and (len(regions.shoulders) != 2 or regions.warnings):
        raise ValueError(" · ".join(regions.warnings) or "Thiếu mốc vai.")
    for field in ("shirt", "garment"):
        if getattr(recipe, field) and not regions.confidence >= rules[field]["min_confidence"]:
            raise ValueError("Trang phục không rõ.")
    if recipe.garment and recipe.margin > rules["garment"]["max_margin_pct"]:
        raise ValueError("Nới biên áo vượt giới hạn quy tắc.")
    if (recipe.light or recipe.saturation) and any("cằm" in warning for warning in regions.warnings):
        raise ValueError("Mốc mặt không rõ.")
    if recipe.geometry:
        motion = correction(regions, lm, recipe, rules)
        notes = plan.reasons + (
            f"Vai {recipe.balance}% theo {motion[1]} · dịch {motion[0]:+.2f} px/bên",
        )
        plan = replace(plan, motion=motion, reasons=notes)
    if recipe.garment:
        plan = replace(
            plan,
            reasons=plan.reasons
            + (f"Áo · biên {recipe.margin}% · rộng {recipe.scale}% · hạ {recipe.height}%",),
        )
    return plan


def clothing_alpha(clothes, background, alpha, guard, margin):
    allowed = clothes
    if margin:
        radius = max(1, round(clothes.width * margin / 100))
        grown = cv2.dilate(np.asarray(clothes), np.ones((2 * radius + 1,) * 2, np.uint8))
        allowed = ImageChops.lighter(clothes, ImageChops.multiply(Image.fromarray(grown), background))
    return ImageChops.multiply(
        ImageChops.multiply(allowed, alpha), guard.point(lambda v: 0 if v else 255)
    )


def build(
    source, key, regions, lm, recipe, garment=None, manual_guard=None, *, plan=None, photoshop=False
):
    """Bind planned edits to masks. Photoshop batch skips all preview colour pixels."""
    plan = plan or plan_edits(source, regions, lm, recipe)
    recipe = plan.recipe
    stack = LayerStack(key, source.size)
    if not recipe.active:
        return stack
    image = source if photoshop else source.copy()
    size = source.size
    guard = regions.mask("protect", size)
    if manual_guard is not None:
        guard = ImageChops.lighter(guard, manual_guard)

    def add(name, rgb, mask, protect=None, operation=None):
        nonlocal stack
        if protect is not None:
            mask = ImageChops.multiply(mask, protect.point(lambda v: 0 if v else 255))
        box = mask.getbbox()
        if not box:
            raise ValueError("Vùng trống · " + name)
        if operation:
            if photoshop:
                patch = None
            else:
                from photomaster.standalone.portrait import render_adjustment

                patch = render_adjustment(image, box, operation)
        else:
            patch = rgb.crop(box) if rgb is not None else None
        layer = RegionLayer(name, box, patch, mask.crop(box), adjustment=operation)
        if not photoshop:
            layer.paint(image)
        stack = replace(stack, layers=stack.layers + (layer,))

    if recipe.geometry:
        warp = displacement(regions, lm, recipe, plan.motion)
        if np.any(warp.dx) or np.any(warp.dy):
            moved = None if photoshop else warp.apply(image)
            support = Image.fromarray(((abs(warp.dx) + abs(warp.dy)) > 0).astype(np.uint8) * 255).resize(
                size, Image.Resampling.BILINEAR
            )
            support = support.point(lambda n: 255 if n else 0)
            add("Cân vai", moved, support, guard)
            stack = replace(stack, warp=warp, warp_guard=guard)
    checkpoint()
    if recipe.garment or recipe.shirt:
        clothes = stack.warp_mask(regions.mask("clothes", size))
        if recipe.garment:
            template = garment if garment is not None else load_garment(recipe.garment)
            fit = fit_garment(template, regions, lm, size, recipe)
            bg = (
                stack.warp_mask(regions.mask("background", size))
                if "background" in regions.masks
                else Image.new("L", size)
            )
            extra = clothing_alpha(clothes, bg, fit.getchannel("A"), guard, recipe.margin)
            stack = replace(stack, extension=extra)
            clothes = ImageChops.lighter(clothes, extra)
            add(
                "Trang phục · " + Path(recipe.garment).stem,
                fit.convert("RGB"),
                extra,
                guard,
            )
        if recipe.shirt:
            add("Màu áo", None, clothes, guard, ("Độ bão hòa", recipe.shirt))
    if recipe.light or recipe.saturation:
        skin = ImageChops.lighter(regions.mask("face", size), regions.mask("neck", size))
        if recipe.light:
            add("Sáng da", None, skin, manual_guard, ("Độ sáng", recipe.light))
        if recipe.saturation:
            add("Màu da", None, skin, manual_guard, ("Độ bão hòa", recipe.saturation))
    if recipe.hair:
        add("Ánh sáng tóc", None, regions.mask("hair", size), manual_guard, ("Độ sáng", recipe.hair))
    return stack
