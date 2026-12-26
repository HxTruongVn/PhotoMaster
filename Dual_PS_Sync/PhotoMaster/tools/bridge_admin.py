"""Optional Windows UAC step. Only copy the five bundled Bridge files after confirmation."""

import ctypes
import hashlib
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import bridge_install as bridge


def signature():
    return hashlib.sha256(
        b"".join(hashlib.sha256((bridge.SOURCE / name).read_bytes()).digest() for name in bridge.FILES)
    ).hexdigest()


def copy_confirmed(path, expected):
    folder = Path(path)
    if (
        folder != folder.resolve()
        or folder.name.lower() != "photomasterbridge"
        and not bridge.owns(folder)
    ):
        raise ValueError("Sai thư mục Bridge")
    if signature() != expected:
        raise ValueError("Gói Bridge đã thay đổi.")
    bridge.copy_files(folder)


def wait_copy(kernel, handle):
    code = ctypes.c_uint32()
    result = kernel.WaitForSingleObject(handle, 120_000)
    if result == 258:
        raise TimeoutError(
            "Đã chờ tiến trình chép Bridge 120 giây. Tiến trình có thể còn chạy. Không cài lần nữa trước khi kiểm tra."
        )
    if result != 0 or not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value:
        raise OSError("Windows chưa chép được Bridge. Đóng Photoshop, kiểm tra thư mục rồi thử lại.")


def request(folder, owner=0):
    from ctypes import wintypes as wt

    if getattr(sys, "frozen", False):
        raise PermissionError("Hãy chọn nơi cài có quyền ghi.")

    class Execute(ctypes.Structure):
        _fields_ = [
            ("cbSize", wt.DWORD),
            ("fMask", wt.ULONG),
            ("hwnd", wt.HWND),
            ("lpVerb", wt.LPCWSTR),
            ("lpFile", wt.LPCWSTR),
            ("lpParameters", wt.LPCWSTR),
            ("lpDirectory", wt.LPCWSTR),
            ("nShow", ctypes.c_int),
            ("hInstApp", wt.HINSTANCE),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", wt.LPCWSTR),
            ("hkeyClass", wt.HKEY),
            ("dwHotKey", wt.DWORD),
            ("hIcon", wt.HANDLE),
            ("hProcess", wt.HANDLE),
        ]

    args = subprocess.list2cmdline(["-I", "-B", str(Path(__file__).resolve()), str(folder), signature()])
    operation = Execute(
        cbSize=ctypes.sizeof(Execute),
        fMask=0x40 | 0x100,
        hwnd=owner,
        lpVerb="runas",
        lpFile=getattr(sys, "_base_executable", sys.executable),
        lpParameters=args,
        nShow=0,
    )
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if not shell.ShellExecuteExW(ctypes.byref(operation)):
        err = ctypes.get_last_error()
        if err == 1223:
            raise OSError("Đã hủy cấp quyền Windows. Chưa cài Bridge.")
        raise ctypes.WinError(err)
    handle = wt.HANDLE(operation.hProcess)
    try:
        wait_copy(kernel, handle)
    finally:
        kernel.CloseHandle(handle)
    return True


if __name__ == "__main__":
    copy_confirmed(sys.argv[1], sys.argv[2])
