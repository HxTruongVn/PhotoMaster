"""State lives inside this installation. Never persist an absolute launch path."""

import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".venv"
PY = ENV / "Scripts" / "python.exe"
MANIFEST = ROOT / "PhotoMasterBridge" / "manifest.json"
APP_PS = ROOT / "PhotoMaster_Photoshop.pyw"
LOCATION = ENV / ".pm-location"
BRIDGE = ENV / ".pm-bridge"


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
        return bridge_install.configured() is not None
    return MANIFEST.is_file()


def mark_connected():
    if ENV.is_dir():
        try:
            remember(BRIDGE)
        except OSError:
            pass


def set_photoshop(path):
    """Store the user's choice locally. Prefer a relative path for a bundled folder."""
    path = Path(path).resolve()
    if path.name.lower() != "photoshop.exe" or not path.is_file():
        raise ValueError("Hãy chọn đúng tệp Photoshop.exe.")
    choice = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
    (ROOT / ".photoshop-path").write_text(str(choice), encoding="utf-8")


def chosen_photoshop():
    try:
        raw = (ROOT / ".photoshop-path").read_text(encoding="utf-8").strip()
        candidate = (ROOT / raw).resolve()
        if candidate.name.lower() == "photoshop.exe" and candidate.is_file():
            return str(candidate)
    except (OSError, ValueError, RuntimeError):
        pass
    return None
