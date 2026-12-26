"""Runtime paths. Bundled data may be extracted to a new folder on each launch."""

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
RESOURCES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
EXECUTABLE = Path(sys.executable).resolve()
APP_DIR = EXECUTABLE.parent if FROZEN else RESOURCES
USER_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "PhotoMaster"
LOG_DIR = USER_DIR / "logs"
PS_ENTRY = EXECUTABLE if FROZEN else APP_DIR / "PhotoMaster_Photoshop.pyw"


def icons():
    source = RESOURCES / "Icon"
    if not FROZEN:
        return source
    # The editable icons must outlive the one-file extraction directory.
    dest = USER_DIR / "Icon"
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for file in source.rglob("*"):
            if file.suffix not in {".svg", ".json"} or not file.is_file():
                continue
            target = dest / file.relative_to(source)
            if not target.resolve().is_relative_to(dest.resolve()):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                payload = file.read_bytes()
                with target.open("xb") as out:
                    out.write(payload)
            except FileExistsError:
                continue
        return dest
    except OSError:
        return source
