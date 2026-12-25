"""Photo dimensions and custom centimetre parsing. Existing presets retain pixel sizes."""

SPEC_DEFAULT = {
    "13x18": {
        "w": 1500,
        "h": 2126,
        "dist": 0.20,
        "y": 0.67,
        "h_mm": 180.0,
        "strict": False,
        "head_min": 85.0,
        "head_max": 120.0,
    },
    "Quân Phục": {
        "w": 1500,
        "h": 2126,
        "dist": 0.17,
        "y": 0.60,
        "h_mm": 180.0,
        "strict": False,
        "head_min": 85.0,
        "head_max": 120.0,
    },
    "(4x6)phổ thông ": {
        "w": 472,
        "h": 709,
        "dist": 0.20,
        "y": 0.67,
        "h_mm": 60.0,
        "strict": False,
        "head_min": 32.0,
        "head_max": 44.0,
    },
    "VN Passport (4x6)": {
        "w": 1200,
        "h": 1800,
        "dist": 0.25,
        "y": 0.62,
        "h_mm": 60.0,
        "strict": True,
        "head_min": 36.0,
        "head_max": 45.0,
    },
    "MỸ (5x5)": {
        "w": 1200,
        "h": 1200,
        "dist": 0.25,
        "y": 0.48,
        "h_mm": 50.8,
        "strict": True,
        "head_min": 25.0,
        "head_max": 35.0,
    },
    "CHÂU ÂU (3.5x4.5)": {
        "w": 1050,
        "h": 1350,
        "dist": 0.25,
        "y": 0.55,
        "h_mm": 45.0,
        "strict": True,
        "head_min": 32.0,
        "head_max": 36.0,
    },
    "China Visa": {
        "w": 990,
        "h": 1440,
        "dist": 0.25,
        "y": 0.60,
        "h_mm": 48.0,
        "strict": True,
        "head_min": 28.0,
        "head_max": 33.0,
    },
    "Korea Visa": {
        "w": 1050,
        "h": 1350,
        "dist": 0.25,
        "y": 0.58,
        "h_mm": 45.0,
        "strict": True,
        "head_min": 32.0,
        "head_max": 36.0,
    },
    "Taiwan Visa": {
        "w": 1050,
        "h": 1350,
        "dist": 0.25,
        "y": 0.65,
        "h_mm": 45.0,
        "strict": True,
        "head_min": 32.0,
        "head_max": 36.0,
    },
    "ẤN ĐỘ  Visa (5x5)": {
        "w": 1500,
        "h": 1500,
        "dist": 0.25,
        "y": 0.50,
        "h_mm": 50.8,
        "strict": True,
        "head_min": 25.0,
        "head_max": 35.0,
    },
    "Canada Visa (5x7)": {
        "w": 1500,
        "h": 2100,
        "dist": 0.25,
        "y": 0.58,
        "h_mm": 70.0,
        "strict": True,
        "head_min": 31.0,
        "head_max": 36.0,
    },
}


def try_parse_size(text, dpi):
    try:
        text = text.lower().strip()
        if "x" in text:
            w, h = text.split("x")
            w_cm, h_cm = float(w), float(h)
            h_mm = h_cm * 10.0
            return {
                "w": int((w_cm / 2.54) * dpi),
                "h": int((h_cm / 2.54) * dpi),
                "h_mm": h_mm,
                "strict": False,
                "head_min": round(h_mm * 0.62, 1),
                "head_max": round(h_mm * 0.80, 1),
            }
    except Exception:
        pass
    return None


def resolve_preset(choice, dpi):
    choice = choice.strip()
    for name, spec in SPEC_DEFAULT.items():
        if name.strip() == choice:
            return dict(spec)
    parsed = try_parse_size(choice, dpi)
    if parsed:
        return dict(parsed, dist=0.25, y=0.60)
    return dict(SPEC_DEFAULT["13x18"])
