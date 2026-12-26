"""Window placement and non-activating Windows z-order. No document or Bridge access."""

from dataclasses import dataclass
import os
from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtWidgets import QApplication, QLayout

MINI = QSize(240, 36)
DEFAULT_INSET = 160


def corner(bounds, inset):
    return QPoint(max(bounds.left(), bounds.right() + 1 - MINI.width() - inset), bounds.top())


@dataclass(frozen=True)
class Desktop:
    photoshop: bool = False
    minimized: bool = False
    monitor: str = ""
    other: int = 0


class WindowsDesktop:
    """Identify the foreground process once per HWND/PID change, including floating PS documents."""

    def __init__(self):
        self.frame = None
        self.last = None
        self.is_ps = False

    @staticmethod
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

    @staticmethod
    def owner(hwnd):
        import ctypes
        from ctypes import wintypes as wt

        ancestor = ctypes.windll.user32.GetAncestor
        ancestor.argtypes = (wt.HWND, wt.UINT)
        ancestor.restype = wt.HWND
        return ancestor(hwnd, 3) or hwnd

    def read(self):
        import win32gui as gui, win32api, win32process

        fg = gui.GetForegroundWindow()
        pid = win32process.GetWindowThreadProcessId(fg)[1] if fg else 0
        if self.last != (fg, pid):
            self.is_ps = False
            if pid and pid != os.getpid():
                try:
                    self.is_ps = self.photoshop_process(pid)
                except OSError:
                    pass
                except win32api.error:
                    pass
            self.last = (fg, pid)
        if self.is_ps:
            root = self.owner(fg)
            if win32process.GetWindowThreadProcessId(root)[1] == pid:
                self.frame = (root, pid)
        minimized = False
        monitor = ""
        if self.frame:
            handle, owner = self.frame
            if not gui.IsWindow(handle) or win32process.GetWindowThreadProcessId(handle)[1] != owner:
                self.frame = None
            else:
                minimized = bool(gui.IsIconic(handle))
                target = fg if self.is_ps else handle
                try:
                    monitor = win32api.GetMonitorInfo(win32api.MonitorFromWindow(target, 2))["Device"]
                except (AttributeError, KeyError, win32api.error):
                    # Monitor metadata is optional. Qt can place Mini on its own screen.
                    monitor = ""
        return Desktop(
            self.is_ps and not minimized, minimized, monitor, fg if pid and pid != os.getpid() else 0
        )


def native_pin(window, top, other):
    if os.name != "nt":
        return
    import win32gui as gui, win32con as wc

    hwnd = int(window.winId())
    flags = wc.SWP_NOMOVE | wc.SWP_NOSIZE | wc.SWP_NOACTIVATE | wc.SWP_NOOWNERZORDER
    gui.SetWindowPos(hwnd, wc.HWND_TOPMOST if top else wc.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
    # Demotion can place us at the front of the normal band. Keep the user's app above us.
    if not top and other and gui.GetForegroundWindow() == other and gui.IsWindow(other):
        if not gui.GetWindowLong(other, wc.GWL_EXSTYLE) & wc.WS_EX_TOPMOST:
            gui.SetWindowPos(hwnd, other, 0, 0, 0, 0, flags)


class Display:
    def __init__(self, w):
        self.w = w
        self.desktop = WindowsDesktop()
        self.active_top = False
        self.auto_minimized = False
        self.screen_name = ""
        self.was_ps = False
        self.reported = False
        self.timer = QTimer(w)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.tick)
        self.previous_mode = w.display_mode.currentIndex()
        w.pin_button.clicked.connect(self.pin_clicked)
        w.display_mode.currentIndexChanged.connect(self.changed)
        w.mini_inset.valueChanged.connect(self.position_if_mini)
        w.auto_mini.toggled.connect(self.changed)
        self.changed()

    def pin_clicked(self):
        w = self.w
        idx = (
            self.previous_mode
            if w.display_mode.currentData() == "always"
            else w.display_mode.findData("always")
        )
        w.display_mode.setCurrentIndex(idx)

    def changed(self, *_):
        smart = self.w.display_mode.currentData() == "smart"
        pinned = self.w.display_mode.currentData() == "always"
        if not pinned:
            self.previous_mode = self.w.display_mode.currentIndex()
        self.w.pin_button.setChecked(pinned)
        self.w.pin_button.setToolTip(
            "Bỏ ghim và trở lại chế độ trước" if pinned else "Luôn hiển thị trên cùng"
        )
        self.w.auto_mini.setEnabled(smart)
        self.was_ps = False
        if smart and os.name == "nt":
            self.timer.start()
        else:
            self.timer.stop()
        QTimer.singleShot(0, self.tick)

    def position_if_mini(self, *_):
        if self.w.is_mini:
            self.position()

    def position(self):
        w = self.w
        screen = next(
            (s for s in QApplication.screens() if s.name() and s.name() == self.screen_name), None
        )
        screen = (
            screen
            or QApplication.screenAt(w.frameGeometry().center())
            or w.screen()
            or QApplication.primaryScreen()
        )
        w.move(corner(screen.availableGeometry(), w.mini_inset.value()))

    def tick(self):
        w = self.w
        if w._is_closing or not w.isVisible():
            return
        try:
            smart = w.display_mode.currentData() == "smart"
            state = self.desktop.read() if smart and os.name == "nt" else Desktop()
            self.apply(state)
        except Exception as exc:
            if not self.reported:
                from photomaster.diagnostics import _log_error

                _log_error("Chế độ cửa sổ", str(exc))
                self.reported = True
            if self.active_top:
                try:
                    native_pin(w, False, 0)
                    self.active_top = False
                except Exception:
                    pass

    def apply(self, state):
        w = self.w
        mode = w.display_mode.currentData()
        smart = mode == "smart"
        ps = smart and state.photoshop
        modal = (
            QApplication.activeModalWidget() is not None
            or QApplication.activePopupWidget() is not None
            or w._editing_mask
        )
        top = mode == "always" or (ps and not modal and not w.isMinimized())
        if top != self.active_top:
            native_pin(w, top, state.other)
            self.active_top = top
        if modal:
            return
        if self.auto_minimized and not w.isMinimized():
            self.auto_minimized = False
        if smart and state.minimized:
            if not w.isMinimized() and not w._running and (w.is_mini or not w.isActiveWindow()):
                self.auto_minimized = True
                w.showMinimized()
            self.was_ps = False
            return
        if self.auto_minimized and (not smart or ps):
            self.auto_minimized = False
            # Preserve maximized state, without activating the window.
            previous = w.testAttribute(Qt.WA_ShowWithoutActivating)
            w.setAttribute(Qt.WA_ShowWithoutActivating, True)
            w.setWindowState(w.windowState() & ~Qt.WindowMinimized)
            w.setAttribute(Qt.WA_ShowWithoutActivating, previous)
        if w.isMinimized():
            return
        moved = state.monitor != self.screen_name
        self.screen_name = state.monitor
        if ps and not self.was_ps and w.auto_mini.isChecked() and not w.is_mini:
            if w._running or w._preview_grabbing or w.isActiveWindow():
                return
            w.toggle_mini_ui()
        if ps and w.is_mini and (moved or not self.was_ps):
            self.position()
        self.was_ps = ps


def toggle(w):
    if not w.is_mini:
        w.standard_maximized = w.isMaximized()
        rect = w.normalGeometry() if w.standard_maximized else w.geometry()
        w.standard_pos = rect.topLeft() if w.standard_maximized else w.pos()
        w.standard_size = rect.size()
        if w.standard_maximized:
            w.setWindowState(w.windowState() & ~Qt.WindowMaximized)
    visible = w.isVisible()
    w.is_mini = not w.is_mini
    flags = Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    w.setWindowFlags(w.windowFlags() | flags if w.is_mini else w.windowFlags() & ~flags)
    w.btn_close.setVisible(w.is_mini)
    layout = w.layout()
    if not w.is_mini:
        w.setMinimumSize(0, 0)
        w.setMaximumSize(16777215, 16777215)
    layout.setSizeConstraint(QLayout.SetNoConstraint if w.is_mini else QLayout.SetDefaultConstraint)
    for ctrl in [w.main_container, w.connection, *w.bar_controls]:
        ctrl.setVisible(not w.is_mini)
    w._sync_mini_button()
    w.btn_main_toggle.setText("" if w.is_mini else "Photo Master")
    title = w.title_bar.layout()
    title.setContentsMargins(*((3, 1, 3, 1) if w.is_mini else (9, 2, 6, 2)))
    title.setSpacing(4 if w.is_mini else -1)
    for button in (w.btn_main_toggle, w.btn_close):
        button.setStyleSheet(
            "QPushButton {padding:2px; min-width:24px; max-width:24px; min-height:22px; max-height:22px;}"
            if w.is_mini
            else ""
        )
    layout.activate()
    if w.is_mini:
        w.setFixedSize(MINI)
        w.display.position()
    else:
        w.resize(w.standard_size)
        w.move(w.standard_pos)
        w._clamp_to_screen()
        if w.standard_maximized:
            w.setWindowState(w.windowState() | Qt.WindowMaximized)
    if visible:
        prev = w.testAttribute(Qt.WA_ShowWithoutActivating)
        w.setAttribute(Qt.WA_ShowWithoutActivating, True)
        w.show()
        w.setAttribute(Qt.WA_ShowWithoutActivating, prev)
        if w.display.active_top:
            native_pin(w, True, 0)
