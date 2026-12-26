"""Refresh Tk 8.6 fallback rasters from the same SVG assets used by Qt."""

import base64
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication
from photomaster.ui.icons import icon
from photomaster.icon_catalog import DEFAULT


def main():
    app = QGuiApplication([])
    data = {}
    for key in ("app", "settings", "log", "folder", "close", "install", "apply"):
        color = None if key == "app" else "#ffffff" if key in ("install", "apply") else "#17212f"
        size = 40 if key == "app" else 16
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not icon(key, color).pixmap(size, size).save(buf, "PNG"):
            raise ValueError(key)
        data[key] = base64.b64encode(bytes(buf.data())).decode("ascii")
    (DEFAULT / "setup.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
