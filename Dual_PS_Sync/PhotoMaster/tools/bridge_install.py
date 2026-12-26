"""Install only the five Bridge assets. The app and plugin may live on different drives."""

import json
import os
from pathlib import Path
import shutil
import uuid
from contextlib import contextmanager

from photomaster.paths import RESOURCES, USER_DIR

SOURCE = RESOURCES / "PhotoMasterBridge"
CONFIG = USER_DIR / "bridge.json"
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


def owns(folder):
    """A valid plugin ID permits repair of a partial copy."""
    try:
        f = folder / "manifest.json"
        if f.is_symlink() or not f.is_file() or f.stat().st_size > 1024 * 1024:
            return False
        doc = json.loads(f.read_text(encoding="utf-8-sig"))
        return isinstance(doc, dict) and doc.get("id") == PLUGIN_ID
    except (OSError, ValueError, RecursionError):
        return False


def saved():
    try:
        path = Path(json.loads(CONFIG.read_text(encoding="utf-8-sig"))["directory"])
        if path.is_absolute() and path.resolve() == path:
            return path
    except (OSError, ValueError, KeyError, TypeError, RecursionError, RuntimeError):
        pass


def configured():
    path = saved()
    if path and valid(path):
        return path


def version(folder):
    if not owns(folder):
        return ""
    return str(
        json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig")).get("version", "?")
    )


def remember(folder):
    folder = folder.resolve()
    if not valid(folder):
        raise ValueError("Bản Bridge chưa đầy đủ hoặc sai mã plugin.")
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.parent / (".bridge-" + uuid.uuid4().hex + ".tmp")
    with tmp.open("x", encoding="utf-8") as file:
        json.dump({"directory": str(folder)}, file, ensure_ascii=False, indent=2)
    try:
        os.replace(tmp, CONFIG)
    finally:
        tmp.unlink(missing_ok=True)


def destination(selected):
    selected = Path(selected)
    if selected.is_symlink():
        raise ValueError("Chọn thư mục thật thay cho liên kết.")
    parent = selected.resolve()
    if not parent.is_dir():
        raise ValueError("Hãy chọn một thư mục có sẵn.")
    if parent.name.casefold() == "photomasterbridge" or owns(parent):
        target = parent
    else:
        if (parent / "manifest.json").exists():
            raise ValueError("Đây là thư mục của plugin khác.")
        target = parent / "PhotoMasterBridge"
    if target.is_symlink() or target.resolve() != target:
        raise ValueError("Hãy chọn trực tiếp thư mục đích, không dùng liên kết.")
    if target.exists() and (not target.is_dir() or (any(target.iterdir()) and not owns(target))):
        raise ValueError("Thư mục đích đã chứa dữ liệu khác hoặc Bridge không đầy đủ. Chọn nơi khác.")
    for name in FILES:
        f = target / name
        if f.is_symlink() or f.resolve() != f or (f.exists() and not f.is_file()):
            raise ValueError("Tệp Bridge không an toàn · " + name)
    return target


def identical(folder):
    return (
        valid(folder)
        and valid(SOURCE)
        and all((folder / name).read_bytes() == (SOURCE / name).read_bytes() for name in FILES)
    )


def backup_existing(folder):
    root = CONFIG.parent / "backups" / "Bridge"
    root.mkdir(parents=True, exist_ok=True)
    backup = root / ("before-" + uuid.uuid4().hex)
    backup.mkdir()
    for name in FILES:
        if (folder / name).is_file():
            shutil.copy2(folder / name, backup / name)
    return backup


def validate_target(folder):
    if not valid(SOURCE):
        raise ValueError("Thiếu tệp Bridge gốc.")
    if folder != destination(folder if folder.exists() else folder.parent):
        raise ValueError("Thư mục đích đã thay đổi. Hãy chọn lại.")
    if folder.is_relative_to(SOURCE) or SOURCE.is_relative_to(folder):
        raise ValueError(
            "Chọn thư mục plugin ngoài bộ nguồn hoặc dùng trực tiếp manifest.json với UXP Developer Tool."
        )


@contextmanager
def staging(parent):
    # CPython tempfile may treat Windows ACL denials as name collisions.
    # One mkdir attempt, so access denied goes straight to the UAC handler.
    stage = parent / (".pm-stage-" + uuid.uuid4().hex)
    stage.mkdir()
    try:
        yield stage
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def copy_files(folder, commit=None):
    """Stage all five files first. Roll back each applied file when a replacement fails."""
    validate_target(folder)
    with staging(folder.parent) as stage:
        old = stage / "old"
        old.mkdir()
        for name in FILES:
            shutil.copyfile(SOURCE / name, stage / name)
            if (folder / name).is_file():
                shutil.copy2(folder / name, old / name)
        if not identical(stage):
            raise OSError("Bản sao Bridge chưa khớp.")
        created = not folder.exists()
        if created:
            folder.mkdir()
        changed = []
        try:
            for name in FILES:
                dst = folder / name
                if (old / name).exists():
                    os.replace(stage / name, dst)
                else:
                    with dst.open("xb") as out:
                        changed.append(name)
                        out.write((stage / name).read_bytes())
                    continue
                changed.append(name)
            if not identical(folder):
                raise OSError("Kiểm tra Bridge sau cài thất bại.")
            if commit:
                commit(folder)
        except Exception:
            for name in reversed(changed):
                if (old / name).is_file():
                    os.replace(old / name, folder / name)
                else:
                    (folder / name).unlink(missing_ok=True)
            if created and not any(folder.iterdir()):
                folder.rmdir()
            raise


def install(folder, *, update=False, elevate=None):
    validate_target(folder)
    if identical(folder):
        remember(folder)
        return None
    existing = owns(folder)
    if existing and not update:
        raise FileExistsError("Cần xác nhận trước khi cập nhật Bridge.")
    backup = backup_existing(folder) if existing else None
    config_failed = False

    def commit(target):
        nonlocal config_failed
        try:
            remember(target)
        except PermissionError:
            config_failed = True
            raise

    try:
        copy_files(folder, commit)
    except PermissionError:
        if config_failed:
            raise
        if elevate is None or not elevate(folder):
            raise
        if not identical(folder):
            raise OSError("Cài đặt chưa xong. Kiểm tra quyền ghi và đóng Photoshop.")
        remember(folder)
    return backup
