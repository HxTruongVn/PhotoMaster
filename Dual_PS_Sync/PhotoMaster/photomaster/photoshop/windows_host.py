"""Photoshop process detection on Windows."""

import ctypes
import glob
import os
import winreg


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _is_photoshop_running():
    try:
        kernel = ctypes.windll.kernel32
        kernel.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        snapshot = kernel.CreateToolhelp32Snapshot(0x00000002, 0)
        if not snapshot or snapshot == ctypes.c_void_p(-1).value:
            return False
        try:
            snapshot = ctypes.c_void_p(snapshot)
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            if not ctypes.windll.kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                return False
            while True:
                if entry.szExeFile.lower() == "photoshop.exe":
                    return True
                if not ctypes.windll.kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
        finally:
            ctypes.windll.kernel32.CloseHandle(snapshot)
    except Exception:
        pass
    return False


def _find_photoshop_exe():
    import shutil
    from tools.installation import chosen_photoshop
    custom = chosen_photoshop() or os.environ.get("PHOTOMASTER_PS_EXE")
    if custom and os.path.isfile(custom):
        return custom
    executable = shutil.which("Photoshop.exe")
    if executable:
        return executable
    found = []
    for base in (
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
    ):
        if base:
            found.extend(glob.glob(os.path.join(base, "Adobe", "Adobe Photoshop*", "Photoshop.exe")))
    if found:
        return sorted(found)[-1]
    try:
        key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Photoshop.exe"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "")
            if os.path.exists(value):
                return value
    except Exception:
        pass
    return None


# ======================
