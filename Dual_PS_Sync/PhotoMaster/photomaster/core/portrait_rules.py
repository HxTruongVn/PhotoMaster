"""Read the policy once per transaction. No graphics backend or UI dependencies."""

from dataclasses import dataclass, replace
import hashlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .portrait_tools import Recipe
import json
import math
import numpy as np
from PIL import Image
from photomaster.paths import APP_DIR, RESOURCES, USER_DIR, FROZEN

DEFAULT = RESOURCES / "Presets" / "PortraitRules.json"
LOCAL = (USER_DIR if FROZEN else APP_DIR) / "PortraitRules.local.json"


def editable_file():
    LOCAL.parent.mkdir(parents=True, exist_ok=True)
    try:
        with LOCAL.open("xb") as stream:
            stream.write(DEFAULT.read_bytes())
    except FileExistsError:
        pass
    return LOCAL


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Trùng khóa " + key)
        result[key] = value
    return result


def validate(data):
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "balance", "light", "saturation", "hair", "shirt", "garment"}
        or type(data["schema"]) is not int
        or data["schema"] != 1
    ):
        raise ValueError("Sai phiên bản hoặc danh sách hạng mục")

    def check(name, **limits):
        rule = data[name]
        if not isinstance(rule, dict) or set(rule) != set(limits):
            raise ValueError("Sai danh sách tham số " + name)
        for k, (low, high) in limits.items():
            val = rule[k]
            types = (int, float) if isinstance(low, float) else (int,)
            if type(val) not in types or not low <= val <= high or not math.isfinite(val):
                raise ValueError(f"{name}.{k} cần nằm trong [{low}, {high}]")

    check(
        "balance",
        strength_pct=(0, 100),
        ignore_below_px=(0.0, 50),
        reject_above_span_pct=(1.0, 25),
        max_move_per_side_pct=(0.0, 7.5),
    )
    for field in ("light", "saturation", "hair"):
        check(
            field,
            mask_min=(1, 255),
            min_pixels=(1, 1000000),
            skip_below=(1, 255),
            target_min=(1, 255),
            target_max=(1, 255),
            max_change_pct=(0, 100 if field == "saturation" else 40),
        )
        r = data[field]
        if not r["skip_below"] <= r["target_min"] <= r["target_max"]:
            raise ValueError("Sai thứ tự ngưỡng " + field)
    check("shirt", min_confidence=(0.0, 1))
    check("garment", min_confidence=(0.0, 1), max_margin_pct=(0, 15))
    return data


def load_rules(path=None):
    path = path or (LOCAL if LOCAL.exists() else DEFAULT)
    try:
        data = validate(json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Lỗi quy tắc {path} · {exc}") from exc
    return data


def revision(rules):
    return hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()[:12]


@dataclass(frozen=True)
class EditPlan:
    recipe: "Recipe"
    reasons: tuple
    version: str
    motion: tuple | None = None


def decide(recipe, source, regions, rules):
    """Measure the input once. Manual values take precedence over automatic proposals."""
    changes = {"auto": ()}
    notes = []
    labels = {
        "light": "Sáng da",
        "saturation": "Màu da",
        "hair": "Sáng tóc",
        "balance": "Vai",
        "trim": "Nâng",
        "width": "Rộng vai",
        "shirt": "Màu áo",
    }
    channels = {}
    for field in dict.fromkeys(recipe.auto):
        r = rules[field]
        if field == "balance":
            changes[field] = r["strength_pct"]
            continue
        if not channels:
            small = source.resize(regions.masks["face"].shape[::-1], Image.Resampling.BILINEAR)
            channels["image"] = small
        key = "S" if field == "saturation" else "L"
        if key not in channels:
            small = channels["image"]
            channels[key] = np.asarray(
                small.convert("HSV").getchannel("S") if key == "S" else small.convert("L")
            )
        mask = regions.masks["hair" if field == "hair" else "face"] >= r["mask_min"]
        if mask.sum() < r["min_pixels"]:
            raise ValueError(f"{field} · Không đủ điểm ảnh tin cậy")
        level = float(np.median(channels[key][mask]))
        target = min(max(level, r["target_min"]), r["target_max"])
        cap = r["max_change_pct"]
        amount = 0 if level < r["skip_below"] else max(-cap, min(cap, round(100 * (target / level - 1))))
        changes[field] = amount
        reason = (
            "dưới ngưỡng"
            if level < r["skip_below"]
            else "đạt"
            if level == target
            else f"đích {target:g}"
        )
        notes.append(f"{labels[field]} {level:g} ({reason}) → {amount:+d}%")
    result = replace(recipe, **changes)
    for field in ("balance", "trim", "width", "light", "saturation", "hair", "shirt"):
        if field not in recipe.auto and getattr(result, field):
            notes.append(f"{labels[field]} tay {getattr(result, field):+d}%")
    return EditPlan(result, tuple(notes), revision(rules))
