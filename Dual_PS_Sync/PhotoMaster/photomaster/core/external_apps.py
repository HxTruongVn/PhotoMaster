"""Build an argument list for a user-selected application."""

import os
from pathlib import Path
import shutil
import sys


from photomaster.paths import FROZEN


def command(target, python=""):
    app = Path(target).expanduser()
    suffix = app.suffix.lower()
    if not app.is_absolute() or suffix not in {".py", ".pyw", ".exe"} or not app.is_file():
        raise ValueError("Chọn tệp .py, .pyw hoặc .exe còn tồn tại.")
    if suffix == ".exe":
        return [str(app)]
    if python:
        runtime = Path(python)
        if not runtime.is_absolute() or not runtime.is_file():
            raise ValueError("Chọn lại Python của ứng dụng.")
    else:
        name = "pythonw.exe" if suffix == ".pyw" else "python.exe"
        runtime = app.parent / ".venv" / "Scripts" / name
        if not runtime.is_file():
            if FROZEN:
                found = shutil.which(name) or shutil.which("python.exe")
                if not found:
                    raise ValueError("Hãy chọn Python của ứng dụng.")
                runtime = Path(found)
            else:
                runtime = Path(sys.executable)
                if os.name == "nt" and runtime.with_name(name).is_file():
                    runtime = runtime.with_name(name)
    return [str(runtime), str(app)]
