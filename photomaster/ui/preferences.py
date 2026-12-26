"""Per-user startup preferences. Never serialize document or batch state."""

import json
import os
import re
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox

from photomaster.core.validation import validate_output

WINDOWS = ("remember", "standard", "mini", "maximized")


def location(local):
    root = QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation)
    return (
        (Path(root) if root else Path.home() / ".config")
        / "PhotoMaster"
        / ("standalone.json" if local else "photoshop.json")
    )


def load(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("Phiên bản cấu hình không phù hợp")
        return data
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        path.rename(path.with_suffix(f".bad-{time.time_ns()}.json"))
        return {}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def flags(w):
    common = dict(
        physical=w.physical,
        hair_fit=w.hair_fit,
        repair=w.repair,
        auto_mini=w.auto_mini,
        auto_regions=w.auto_regions,
        save_regions=w.save_regions,
        strict_regions=w.strict_regions,
        caf=w.caf_enabled,
        cut=w.chk_cut,
        auto_level=w.chk_auto_level,
        reopen=w.chk_reopen,
    )
    if w.local:
        common.update(studio_edges=w.studio_edges, keep_mask=w.keep_mask)
    else:
        common.update(w.ps_options, close_with_ps=w.close_with_ps)
    return common


def capture(w):
    rect = w.normalGeometry() if w.isMaximized() or w.isMinimized() else w.geometry()
    size = w.standard_size if w.is_mini else rect.size()
    state = "mini" if w.is_mini else "maximized" if w.isMaximized() else "standard"
    data = dict(
        window=state,
        x=w.standard_pos.x() if w.is_mini else (rect.x() if w.isMaximized() else w.x()),
        y=w.standard_pos.y() if w.is_mini else (rect.y() if w.isMaximized() else w.y()),
        mini_inset=w.mini_inset.value(),
        standard_maximized=w.standard_maximized if w.is_mini else w.isMaximized(),
        display_mode=w.display_mode.currentData(),
        panel_width=w.panel_width,
        sections={key: toggle.isChecked() for key, toggle in w.sections.items()},
        width=size.width(),
        height=size.height(),
        theme=w.current_theme,
        opacity=w.sld_alpha.value(),
        choice=w.combo.currentText().strip(),
        dpi=w.dpi_input.text().strip(),
        background=w.bg_mode.currentText(),
        color=w.hex_input.text().strip().lstrip("#"),
        **{key: control.isChecked() for key, control in flags(w).items()},
    )
    data["delivery"] = w.output_dialog.values()
    data["caf_options"] = dict(w.caf_options)
    if w.local:
        data["engine"] = w.cut_engine.currentData()
    for attr in ("dist", "y", "move_x", "rot_tune", "bright_tune", "contrast_tune"):
        if attr == "rot_tune" and data["auto_level"]:
            continue
        data["adjust_" + attr] = getattr(w, "sld_" + attr).value()
    return data


def restore_controls(w, data):
    w.restoring = True
    try:
        width = data.get("panel_width")
        if type(width) is int and 390 <= width <= 30000:
            w.panel_width = width
        sections = data.get("sections")
        if isinstance(sections, dict):
            for key, toggle in w.sections.items():
                if type(sections.get(key)) is bool:
                    toggle.setChecked(sections[key])
        inset = data.get("mini_inset")
        if type(inset) is int and 0 <= inset <= 2000:
            w.mini_inset.setValue(inset)
        mode = data.get("display_mode")
        if mode in ("normal", "smart", "always"):
            w.display_mode.setCurrentIndex(w.display_mode.findData(mode))
        theme = data.get("theme")
        if isinstance(theme, str) and w.theme_combo.findText(theme) >= 0:
            w.theme_combo.setCurrentText(theme)
        opacity = data.get("opacity")
        if type(opacity) is int and 20 <= opacity <= 100:
            w.sld_alpha.setValue(opacity)
        try:
            choice = data.get("choice", w.combo.currentText())
            dpi = int(data.get("dpi", 300))
            if not isinstance(choice, str) or len(choice) > 120:
                raise ValueError()
            validate_output(dict(choice=choice, target_dpi=dpi), photoshop=not w.local)
        except (ValueError, TypeError, OverflowError):
            pass
        else:
            w.dpi_input.setText(str(dpi))
            w.combo.setCurrentText(choice)
        for name, widget in flags(w).items():
            if type(data.get(name)) is bool:
                widget.setChecked(data[name])
        from .caf import restore

        restore(w, data.get("caf_options"))
        w.output_dialog.restore(data.get("delivery"))
        if w.local and type(data.get("engine")) is int and data["engine"] in range(4):
            w.cut_engine.setCurrentIndex(max(0, w.cut_engine.findData(data["engine"])))
        color = data.get("color")
        if isinstance(color, str) and re.fullmatch("[a-fA-F0-9]{6}", color):
            w.hex_input.setText(color)
        bg = data.get("background")
        if isinstance(bg, str) and bg in w.bg_mode._buttons:
            w.bg_mode._buttons[bg].setChecked(True)
            w.bg_mode._on_click(bg)
        for attr in ("dist", "y", "move_x", "rot_tune", "bright_tune", "contrast_tune"):
            slider = getattr(w, "sld_" + attr)
            value = data.get("adjust_" + attr)
            if type(value) is int and slider.minimum() <= value <= slider.maximum():
                slider.setValue(value)
    finally:
        w.restoring = False
    w.session.history.clear()
    w.record()


def restore_window(w, data):
    kind = WINDOWS[w.start_mode.currentIndex()]
    if kind == "remember":
        kind = data.get("window")
    x, y = data.get("x"), data.get("y")
    point = QPoint(x, y) if all(type(i) is int and abs(i) < 100000 for i in (x, y)) else w.pos()
    screen = QApplication.screenAt(point) or QApplication.primaryScreen()
    bounds = screen.availableGeometry()
    width, height = data.get("width"), data.get("height")
    if all(type(i) is int and 0 < i < 30000 for i in (width, height)):
        w.resize(min(width, bounds.width()), min(height, bounds.height()))
    w.move(point)
    w._clamp_to_screen()
    if kind == "mini":
        w.toggle_mini_ui()
        w.standard_maximized = data.get("standard_maximized") is True
    if kind == "maximized":
        w.setWindowState(w.windowState() | Qt.WindowMaximized)


class Preferences:
    def __init__(self, w):
        self.w = w
        self.path = location(w.local)
        self.pinned = {}
        self.last = {}
        try:
            settings = load(self.path)
        except OSError as exc:
            QMessageBox.warning(w, "Không đọc được cấu hình", str(exc))
            settings = {}
        for key in ("pinned", "last"):
            if isinstance(settings.get(key), dict):
                setattr(self, key, settings[key])
        w.remember_settings.setChecked(settings.get("remember") is not False or not self.pinned)
        mode = settings.get("startup")
        w.start_mode.setCurrentIndex(WINDOWS.index(mode) if mode in WINDOWS else 0)
        data = self.last if w.remember_settings.isChecked() else self.pinned
        restore_controls(w, data)
        self.shared = self.path.with_name("output.json")
        self.sync_folder(migrate=True)
        restore_window(w, data)
        w.save_defaults.clicked.connect(self.pin)
        w.settings.finished.connect(self.save)
        w.open_config.clicked.connect(self.open_folder)
        w.open_config.setToolTip(str(self.path))

    def sync_folder(self, migrate=False):
        try:
            path = load(self.shared).get("save_dir")
            if not path and migrate:
                for local in (False, True):
                    prefs = load(location(local))
                    selected = prefs.get("last" if prefs.get("remember", True) else "pinned")
                    candidate = selected.get("save_dir") if isinstance(selected, dict) else None
                    if (
                        isinstance(candidate, str)
                        and "\0" not in candidate
                        and Path(candidate).is_absolute()
                    ):
                        self.set_folder(candidate)
                        return
            if isinstance(path, str) and "\0" not in path and Path(path).is_absolute():
                self.w.save_dir = path
                self.w.drive_combo.setText(path)
        except OSError as exc:
            self.w.set_status(f"Không đọc được thư mục dùng chung · {exc}", "orange")
            return False
        return True

    def set_folder(self, path):
        write(self.shared, dict(version=1, save_dir=path))
        self.w.save_dir = path
        self.w.drive_combo.setText(path)

    def save(self, *args):
        w = self.w
        self.last = capture(w)
        if not w.remember_settings.isChecked() and not self.pinned:
            self.pinned = self.last.copy()
        try:
            write(
                self.path,
                dict(
                    version=1,
                    remember=w.remember_settings.isChecked(),
                    startup=WINDOWS[w.start_mode.currentIndex()],
                    last=self.last,
                    pinned=self.pinned,
                ),
            )
            return True
        except (OSError, ValueError) as exc:
            QMessageBox.warning(w, "Không lưu được cấu hình", str(exc))
            return False

    def pin(self):
        self.pinned = capture(self.w)
        self.w.remember_settings.setChecked(False)
        if self.save():
            self.w.settings.accept()
            self.w.set_status("Đã lưu mặc định cho lần mở sau.", "green")

    def open_folder(self):
        if self.save():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent)))
