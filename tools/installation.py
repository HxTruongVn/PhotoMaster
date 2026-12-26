"""State lives inside this installation. Never persist an absolute launch path."""

import hashlib
import os
from pathlib import Path

from photomaster.paths import APP_DIR, FROZEN, RESOURCES, USER_DIR, PS_ENTRY

ROOT = APP_DIR
ENV = ROOT / ".venv"
PY = ENV / "Scripts" / "python.exe"
MANIFEST = RESOURCES / "PhotoMasterBridge" / "manifest.json"
APP_PS = PS_ENTRY
LOCATION = ENV / ".pm-location"
BRIDGE = (USER_DIR if FROZEN else ENV) / ".pm-bridge"


def identity(root):
    return hashlib.sha256(os.fsencode(os.path.normcase(str(root.resolve())))).hexdigest()


def matches(file, root=ROOT):
    try:
        return file.read_text(encoding="ascii").strip() == identity(root)
    except OSError:
        return False


def moved():
    return LOCATION.is_file() and not matches(LOCATION)


def remember(file):
    file.write_text(identity(ROOT), encoding="ascii")


def bridge_ready():
    from . import bridge_install

    if not APP_PS.is_file() or not matches(BRIDGE):
        return False
    if bridge_install.CONFIG.exists():
        folder = bridge_install.configured()
        try:
            return folder is not None and bridge_install.identical(folder)
        except OSError:
            return False
    return MANIFEST.is_file()


def mark_connected():
    if FROZEN or ENV.is_dir():
        try:
            BRIDGE.parent.mkdir(parents=True, exist_ok=True)
            remember(BRIDGE)
        except OSError:
            pass


def set_photoshop(path):
    """Store the user's choice locally. Prefer a relative path for a bundled folder."""
    path = Path(path).resolve()
    if path.name.lower() != "photoshop.exe" or not path.is_file():
        raise ValueError("Hãy chọn đúng tệp Photoshop.exe.")
    choice = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
    directory = USER_DIR if FROZEN else ROOT
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".photoshop-path").write_text(str(choice), encoding="utf-8")


def chosen_photoshop():
    try:
        raw = ((USER_DIR if FROZEN else ROOT) / ".photoshop-path").read_text(encoding="utf-8").strip()
        candidate = (ROOT / raw).resolve()
        if candidate.name.lower() == "photoshop.exe" and candidate.is_file():
            return str(candidate)
    except (OSError, ValueError, RuntimeError):
        pass
    return None
