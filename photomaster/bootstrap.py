"""Windows entry point. Import only the requested desktop backend."""

import atexit
import gc
import sys

import win32api
import win32con
import win32event
import win32gui
import winerror
from PySide6.QtWidgets import (
    QApplication,
)

from photomaster.diagnostics import _write_startup_error
from photomaster.runtime import (
    _APP_CLOSING,
    _ABANDONED,
    _CANCEL_RUN,
    window_title,
)

_single_instance_mutex = None
_cleaned_up = False
_local = True


def _bring_existing_window_to_front():
    try:
        hwnd = win32gui.FindWindow(None, window_title(_local))
        if hwnd:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _ensure_single_instance():
    mutex = win32event.CreateMutex(
        None, False, "Global\\PhotoMasterPySide6SingleInstance" + ("_Local" if _local else "")
    )
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        _bring_existing_window_to_front()
        sys.exit(0)
    return mutex


def release_all_resources():
    global _single_instance_mutex, _cleaned_up
    if _cleaned_up:
        return
    _cleaned_up = True

    _APP_CLOSING.set()
    _CANCEL_RUN.set()

    try:
        if not _local:
            from photomaster.photoshop.bridge import PhotoshopBridge

            PhotoshopBridge.shutdown_server()
    except Exception:
        pass

    # Release the single-instance handle once the listener is closed, even on abandoned jobs.
    if _single_instance_mutex is not None:
        try:
            win32api.CloseHandle(_single_instance_mutex)
        except Exception:
            pass
        _single_instance_mutex = None

    # An unresponsive native worker can still hold a model lock or a file.
    if _ABANDONED.is_set():
        return
    if "photomaster.core.face_analysis" in sys.modules:
        sys.modules["photomaster.core.face_analysis"]._close_mediapipe_models()
    gc.collect()
    from photomaster.runtime import workspace

    if workspace.cache_info().currsize:
        workspace().cleanup()


def main(*, local):
    global _single_instance_mutex, _local
    _local = local
    _single_instance_mutex = _ensure_single_instance()
    atexit.register(release_all_resources)
    try:
        from .core.resources import compact
        import cv2

        cv2.setNumThreads(2 if compact() else min(6, cv2.getNumberOfCPUs()))
        app = QApplication(sys.argv)
        app.aboutToQuit.connect(release_all_resources)
        if local:
            from photomaster.standalone.window import StandaloneWindow as Window
        else:
            from photomaster.photoshop.window import PhotoshopWindow as Window
        window = Window()
        window.show()
        return app.exec()
    except Exception as exc:
        _write_startup_error(exc)
        raise
    finally:
        release_all_resources()
