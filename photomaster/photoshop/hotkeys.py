"""Windows F2 routing. The optional post-close listener imports neither Qt nor image code."""

import os
import subprocess
import sys
import time

from photomaster.paths import APP_DIR, FROZEN


_skip_listener = False


def skip_listener():
    global _skip_listener
    _skip_listener = True


class F2Edge:
    """Decide once per press, even when Shift is released before F2."""

    def __init__(self):
        self.down = True  # Ignore the combination that started this process.

    def sample(self, pressed, shift, other):
        first = pressed and not self.down
        self.down = pressed
        if first and not other:
            return "show" if shift else "export"


def read_action(edge):
    import win32api
    import win32con as vk

    def down(key):
        return bool(win32api.GetAsyncKeyState(key) & 0x8000)

    pressed = down(vk.VK_F2)
    if not pressed or edge.down:
        return edge.sample(pressed, False, False)
    other = any(down(k) for k in (vk.VK_CONTROL, vk.VK_MENU, vk.VK_LWIN, vk.VK_RWIN))
    return edge.sample(True, down(vk.VK_SHIFT), other)


def foreground_allowed(include_app):
    import win32gui
    import win32process

    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return False
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if pid == os.getpid():
        return include_app
    return photoshop_process(pid)


def spawn(mode):
    # Reuse this installation, including its current venv, independent of cwd.
    args = [sys.executable]
    if not FROZEN:
        args.append(str(APP_DIR / "main.py"))
    subprocess.Popen(
        [*args, mode], cwd=str(APP_DIR), creationflags=subprocess.CREATE_NO_WINDOW,
        env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
    )


def after_close():
    from .windows_host import _is_photoshop_running
    from photomaster.diagnostics import _log_error

    try:
        if not _skip_listener and _is_photoshop_running():
            spawn("--wait-shift-f2")
    except Exception as exc:
        _log_error("Không thể chờ Shift+F2", exc)


def wait_for_reopen():
    import win32api
    import win32event
    import win32gui
    import winerror
    from .windows_host import _is_photoshop_running
    from photomaster.runtime import window_title
    from photomaster.diagnostics import _log_error

    guard = win32event.CreateMutex(None, False, r"Local\PhotoMasterShiftF2")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        return 0
    edge = F2Edge()
    next_check = 0
    try:
        while True:
            now = time.monotonic()
            if now >= next_check:
                if win32gui.FindWindow(None, window_title(False)) or not _is_photoshop_running():
                    return 0
                next_check = now + 1
            try:
                if read_action(edge) == "show" and foreground_allowed(False):
                    spawn("--photoshop")
                    return 0
            except Exception as exc:
                _log_error("Shift+F2", exc)
                return 1
            time.sleep(0.035)
    finally:
        guard.Close()


def photoshop_process(pid):
    import ctypes
    from ctypes import wintypes as wt
    import win32api

    query = ctypes.windll.kernel32.QueryFullProcessImageNameW
    query.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
    handle = win32api.OpenProcess(0x1000, False, pid)
    try:
        buf = ctypes.create_unicode_buffer(32768)
        length = wt.DWORD(len(buf))
        return (
            bool(query(int(handle), 0, buf, ctypes.byref(length)))
            and os.path.basename(buf.value).lower() == "photoshop.exe"
        )
    finally:
        handle.Close()
