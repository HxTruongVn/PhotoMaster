"""Source package maintenance. Operates only on inventory files, never whole project trees."""

import ast
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

from . import bridge_install as bridge

INDEX = "release.json"
RECEIPT = ".pm-installed"
BACKUP = ".pm-previous.zip"
REQUIRED = {
    "Setup.cmd",
    "main.py",
    "requirements.txt",
    "PhotoMaster_Photoshop.pyw",
    "PhotoMaster_Standalone.pyw",
    "photomaster/__init__.py",
    "tools/maintenance.py",
    "tools/maintenance_window.py",
    "tools/setup_environment.py",
    "tools/bootstrap.cmd",
    "tools/launch_app.py",
    "tools/setup_window.py",
    "Icon/app.svg",
    *("PhotoMasterBridge/" + f for f in bridge.FILES),
}
ROOT_FILES = {
    "README.md",
    "HUONG_DAN.txt",
    "Setup.cmd",
    "main.py",
    "requirements.txt",
    "PhotoMaster_Photoshop.pyw",
    "PhotoMaster_Standalone.pyw",
}
EXT = {
    "tools": {".py", ".cmd", ".txt"},
    "Icon": {".svg"},
    "Presets": {".json"},
    "docs": {".md"},
    "photomaster": {".py"},
    "PhotoMasterBridge": {".js", ".html", ".json"},
    "tests": {".py", ".cjs"},
    "build": {".py", ".cmd", ".spec", ".iss", ".txt"},
}


def allowed(name):
    if name in ROOT_FILES or name in {"Icon/icons.json", "Icon/setup.json"}:
        return True
    parts = name.split("/")
    return (
        len(parts) > 1
        and Path(name).suffix in EXT.get(parts[0], set())
        and all(
            re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", p)
            and not p.endswith(".")
            and not re.fullmatch(r"(?i)(con|prn|nul|aux|com[0-9]|lpt[0-9])", p.split(".")[0])
            for p in parts
        )
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", v):
        raise ValueError("Sai phiên bản.")
    return tuple(map(int, v.split(".")))


def inventory(raw):
    doc = json.loads(raw)
    version(doc["version"])
    files = doc["files"]
    if (
        doc.get("id") != "photomaster-source"
        or not isinstance(files, dict)
        or not REQUIRED <= files.keys()
        or len(files) > 2000
        or len(set(k.casefold() for k in files)) != len(files)
        or not all(allowed(k) and re.fullmatch("[a-f0-9]{64}", v) for k, v in files.items())
    ):
        raise ValueError("Danh sách tệp Photo Master không hợp lệ.")
    return doc


def check(files):
    doc = inventory(files[INDEX])
    if set(files) != set(doc["files"]) | {INDEX}:
        raise ValueError("Gói thiếu hoặc thừa tệp.")
    for k, expected in doc["files"].items():
        if digest(files[k]) != expected:
            raise ValueError("Tệp đã thay đổi hoặc bị hỏng · " + k)
        if k.endswith((".py", ".pyw")):
            compile(files[k], k, "exec")
    manifest = json.loads(files["PhotoMasterBridge/manifest.json"])
    ver = ast.literal_eval(ast.parse(files["photomaster/__init__.py"]).body[0].value)
    if manifest["id"] != bridge.PLUGIN_ID or manifest["version"] != ver or doc["version"] != ver:
        raise ValueError("Phiên bản Bridge và ứng dụng không khớp.")
    return doc


def read_zip(path):
    with ZipFile(path) as z:
        items = [f for f in z.infolist() if not f.is_dir()]
        if len(items) > 2001 or sum(f.file_size for f in items) > 64 * 1024**2:
            raise ValueError("ZIP quá lớn.")
        files = {}
        for f in items:
            name = f.filename.removeprefix("PhotoMaster/")
            if name in files or (name != INDEX and not allowed(name)):
                raise ValueError("Tên tệp lạ hoặc trùng · " + name)
            files[name] = z.read(f)
    check(files)
    return files


def safe(root, name):
    p = root / name
    if p.is_symlink() or p.resolve() != p or (p.exists() and not p.is_file()):
        raise ValueError("Đích không an toàn · " + str(p))
    return p


def current(root):
    raw = safe(root, INDEX).read_bytes()
    receipt = safe(root, RECEIPT)
    if receipt.exists() and receipt.read_text().strip() != digest(raw):
        raise ValueError("Biên nhận cài đặt không khớp.")
    return inventory(raw)


def installed(root):
    return safe(root, RECEIPT).is_file() and bool(current(root))


def snapshot(root):
    root = root.resolve()
    doc = current(root)
    result = {name: safe(root, name).read_bytes() for name in [*doc["files"], INDEX]}
    check(result)
    return result


def write(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    import uuid

    temp = path.parent / (".pm-write-" + uuid.uuid4().hex)
    temp.touch(exist_ok=False)
    try:
        temp.write_bytes(data)
        # CPython timestamp caches use whole seconds and byte length.
        if path.suffix == ".py" and path.exists():
            old = path.stat()
            stamp = temp.stat().st_mtime_ns
            if old.st_size == len(data) and int(old.st_mtime) == stamp // 10**9:
                os.utime(temp, ns=(stamp, stamp + 10**9))
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def transaction(root, changes):
    before = {}
    for name in changes:
        p = safe(root, name)
        before[name] = p.read_bytes() if p.exists() else None
    applied = []
    try:
        for name, value in changes.items():
            if before[name] == value:
                continue
            p = safe(root, name)
            if (p.read_bytes() if p.exists() else None) != before[name]:
                raise ValueError("Tệp vừa thay đổi · " + name)
            write(p, value)
            applied.append(name)
    except Exception:
        for name in reversed(applied):
            write(root / name, before[name])
        raise


def install(src, dest):
    src = src.resolve()
    dest = dest.resolve()
    if dest.is_relative_to(src) or src.is_relative_to(dest) or (dest.exists() and any(dest.iterdir())):
        raise ValueError("Chọn thư mục trống nằm ngoài bản nguồn.")
    files = snapshot(src)
    dest.mkdir(exist_ok=True)
    transaction(dest, {**files, RECEIPT: digest(files[INDEX]).encode()})


def pack(files):
    from io import BytesIO

    buf = BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr("PhotoMaster/" + k, v)
    return buf.getvalue()


def update(root, files, rollback=False):
    root = root.resolve()
    new = check(files)
    old = snapshot(root)
    if rollback:
        if files != read_zip(safe(root, BACKUP)):
            raise ValueError("Bản sao đã thay đổi.")
    elif version(new["version"]) <= version(inventory(old[INDEX])["version"]):
        raise ValueError("Hãy chọn gói ZIP phiên bản mới hơn.")
    for name in set(files) - set(old):
        if safe(root, name).exists():
            raise ValueError("Đã có tệp riêng · " + name)
    backup = safe(root, BACKUP)
    if backup.exists():
        read_zip(backup)
    changes = {BACKUP: pack(old), **{k: None for k in old.keys() - files.keys()}, **files}
    if installed(root):
        changes[RECEIPT] = digest(files[INDEX]).encode()
    transaction(root, changes)


def remove(root):
    root = root.resolve()
    if not installed(root):
        raise ValueError("Không gỡ mã nguồn chạy trực tiếp.")
    doc = current(root)
    changes = {}
    kept = []
    for name, expected in doc["files"].items():
        p = safe(root, name)
        if not p.exists():
            continue
        if digest(p.read_bytes()) == expected:
            changes[name] = None
        else:
            kept.append(name)
    transaction(root, {**changes, INDEX: None, RECEIPT: None})
    return kept


def detach_bridge(folder):
    folder = folder.resolve()
    if (
        folder == bridge.SOURCE.resolve()
        or folder != bridge.configured()
        or not bridge.identical(folder)
    ):
        raise ValueError("Chỉ gỡ bản Bridge riêng đã chọn và trùng với bản đi kèm.")
    backup = bridge.backup_existing(folder)
    if not bridge.identical(backup):
        raise ValueError("Không tạo được bản sao Bridge.")
    transaction(folder, {name: None for name in bridge.FILES})
    bridge.CONFIG.unlink(missing_ok=True)
    return backup


def ensure_closed():
    if os.name != "nt":
        return
    from ctypes import wintypes as wt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenMutexW.restype = wt.HANDLE
    kernel.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    for suffix in ("", "_Local"):
        handle = kernel.OpenMutexW(0x100000, False, "Global\\PhotoMasterPySide6SingleInstance" + suffix)
        if handle:
            kernel.CloseHandle(handle)
            raise RuntimeError("Đóng cả hai chế độ Photo Master trước khi bảo trì.")
        if ctypes.get_last_error() != 2:
            raise RuntimeError("Không kiểm tra được ứng dụng đang chạy.")


def detach_env(root):
    """Quarantine only a marked Photo Master environment. Do not delete personal files."""
    from .installation import matches

    env = root / ".venv"
    if not env.exists():
        return None
    if (
        env.is_symlink()
        or env.resolve() != env
        or not (env / "pyvenv.cfg").is_file()
        or not matches(env / ".pm-location", root)
    ):
        raise ValueError("Không xác nhận được chủ sở hữu .venv. Giữ nguyên thư mục này.")
    import uuid

    target = root / (".venv-old-" + uuid.uuid4().hex[:10])
    env.rename(target)
    return target


def uninstall(root):
    old = detach_env(root) if (root / ".venv/.pm-location").is_file() else None
    try:
        return remove(root), old
    except Exception:
        if old:
            old.rename(root / ".venv")
        raise


def recycle_backup(root, path):
    """Use the Windows shell with undo. Only allow the exact marked venv just detached."""
    from .installation import matches
    import subprocess

    if (
        os.name != "nt"
        or path.parent != root
        or path.resolve() != path
        or path.is_symlink()
        or not re.fullmatch(r"\.venv-old-[0-9a-f]{10}", path.name)
        or not matches(path / ".pm-location", root)
        or not (path / "pyvenv.cfg").is_file()
    ):
        raise ValueError("Không xác minh được bản dự phòng.")
    command = """$ErrorActionPreference='Stop'
Add-Type -AssemblyName Microsoft.VisualBasic
[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($env:PM_OLD_ENV, [Microsoft.VisualBasic.FileIO.UIOption]::AllDialogs, [Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin, [Microsoft.VisualBasic.FileIO.UICancelOption]::ThrowException)"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", command],
        env=dict(os.environ, PM_OLD_ENV=str(path)),
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=True,
    )
    if path.exists():
        raise OSError("Chưa chuyển vào Thùng rác.")
