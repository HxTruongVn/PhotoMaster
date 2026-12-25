"""Install only the five Bridge assets. The app and plugin may live on different drives."""

import json
import os
from pathlib import Path
import shutil
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "PhotoMasterBridge"
CONFIG = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "PhotoMaster" / "bridge.json"
FILES = ("index.html", "bridge_panel.js", "file_access.js", "portrait_pipeline.js", "manifest.json")
PLUGIN_ID = "com.photomaster.uxp.bridge"


def valid(folder):
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))
        return (
            isinstance(manifest, dict)
            and manifest.get("id") == PLUGIN_ID
            and manifest.get("main") == "index.html"
            and all(
                (folder / name).is_file()
                and (folder / name).stat().st_size > 0
                and not (folder / name).is_symlink()
                for name in FILES
            )
        )
    except (OSError, ValueError, RecursionError):
        return False


def configured():
    try:
        path = Path(json.loads(CONFIG.read_text(encoding="utf-8-sig"))["directory"])
        if path.is_absolute() and valid(path):
            return path
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return None


def remember(folder):
    folder = folder.resolve()
    if not valid(folder):
        raise ValueError("Bản Bridge chưa đầy đủ hoặc sai mã plugin.")
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False) as fp:
        tmp = Path(fp.name)
    try:
        tmp.write_text(
            json.dumps({"directory": str(folder)}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, CONFIG)
    finally:
        tmp.unlink(missing_ok=True)


def destination(selected):
    parent = Path(selected).resolve()
    if not parent.is_dir():
        raise ValueError("Hãy chọn một thư mục có sẵn.")
    if parent.name.casefold() == "photomasterbridge" or valid(parent):
        target = parent
    else:
        target = parent / "PhotoMasterBridge"
    if target.is_symlink() or target.resolve() != target:
        raise ValueError("Hãy chọn trực tiếp thư mục đích, không dùng liên kết.")
    if target.exists() and (not target.is_dir() or (any(target.iterdir()) and not valid(target))):
        raise ValueError("Thư mục đích đã chứa dữ liệu khác hoặc Bridge không đầy đủ. Chọn nơi khác.")
    return target


def identical(folder):
    return (
        valid(folder)
        and valid(SOURCE)
        and all((folder / name).read_bytes() == (SOURCE / name).read_bytes() for name in FILES)
    )


def install(folder, *, update=False):
    """Copy verified assets and preserve unrelated files and a backup on update."""
    if not valid(SOURCE):
        raise ValueError("Thiếu tệp Bridge gốc. Hãy giải nén đầy đủ bộ Photo Master.")
    if folder != destination(folder if folder.exists() else folder.parent):
        raise ValueError("Thư mục đích đã thay đổi. Hãy chọn lại.")
    existing = valid(folder)
    if existing and identical(folder):
        remember(folder)
        return None
    if existing and not update:
        raise FileExistsError("Cần xác nhận trước khi cập nhật Bridge.")
    if folder.is_relative_to(SOURCE) or SOURCE.is_relative_to(folder):
        raise ValueError("Hãy chọn nơi cài riêng cho Bridge.")
    backup = None
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".pm-stage-") as temp:
        stage = Path(temp)
        for name in FILES:
            shutil.copyfile(SOURCE / name, stage / name)
        if not identical(stage):
            raise OSError("Kiểm tra bản sao Bridge thất bại.")
        if existing:
            backup = Path(tempfile.mkdtemp(dir=folder.parent, prefix="PhotoMasterBridge-backup-"))
            for name in FILES:
                shutil.copy2(folder / name, backup / name)
        created = not folder.exists()
        if created:
            folder.mkdir()
        replaced = []
        try:
            for name in FILES:
                if existing:
                    os.replace(stage / name, folder / name)
                else:
                    with (folder / name).open("xb") as out:
                        replaced.append(name)
                        out.write((stage / name).read_bytes())
                    continue
                replaced.append(name)
            if not identical(folder):
                raise OSError("Bản sao tại nơi cài không khớp.")
            remember(folder)
        except Exception:
            for name in reversed(replaced):
                if backup:
                    shutil.copy2(backup / name, folder / name)
                else:
                    (folder / name).unlink(missing_ok=True)
            if created and not any(folder.iterdir()):
                folder.rmdir()
            raise
    return backup
