"""Shared by the stdlib-only installer and the Qt editors."""

import json
from pathlib import Path
from .paths import RESOURCES, icons


def mapping(file):
    try:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


ROOT = icons()
DEFAULT = RESOURCES / "Icon"
FILES = mapping(DEFAULT / "icons.json")
if ROOT != DEFAULT:
    FILES.update(mapping(ROOT / "icons.json"))


def asset(key):
    name = FILES.get(key, key + ".svg")
    if not isinstance(name, str) or not name.lower().endswith(".svg"):
        return None
    try:
        relative = Path(name)
        if relative.anchor or ".." in relative.parts or ":" in name:
            return None
        for root in (ROOT, DEFAULT):
            candidate = (root / relative).resolve()
            if candidate.is_relative_to(root.resolve()) and candidate.is_file():
                return candidate
    except (OSError, ValueError, RuntimeError):
        pass
    return None
