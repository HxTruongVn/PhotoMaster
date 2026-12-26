"""Qt rendering and accessible button labels for the shared icon catalog."""

from functools import lru_cache
from PySide6.QtCore import QSize, Qt, QEvent, QObject
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from photomaster.icon_catalog import asset
from .theme import THEMES


@lru_cache(maxsize=256)
def icon(key, color=None):
    path = asset(key)
    result = QIcon()
    if not path:
        return result
    svg = QSvgRenderer(str(path))
    if not svg.isValid():
        return result
    for state, tint in ((QIcon.Off, color), (QIcon.On, "#ffffff")):
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        with QPainter(pix) as painter:
            svg.render(painter)
            if tint and key != "app":
                painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
                painter.fillRect(pix.rect(), QColor(tint))
        for mode in (QIcon.Normal, QIcon.Active):
            result.addPixmap(pix, mode, state)
    return result


def editor_style(dialog):
    theme = THEMES.get(getattr(dialog.parentWidget(), "current_theme", None), THEMES["Sáng"])
    dialog.ink = theme["text"]
    tick = asset("check")
    indicator = "" if not tick else """
        QCheckBox::indicator {background:@input;border:1px solid #8496ab;border-radius:4px;width:16px;height:16px}
        QCheckBox::indicator:checked {background:#1069bb;image:url("@tick")}
    """.replace("@tick", tick.as_posix())
    for direction in ("up", "down"):
        arrow = asset(direction)
        if arrow:
            indicator += f'QSpinBox::{direction}-arrow {{image:url("{arrow.as_posix()}");width:12px;height:10px}}'
    dialog.setStyleSheet(
        (indicator + """
        QDialog {background:@bg;color:@text}
        QLabel,QCheckBox {color:@text;background:transparent}
        QPushButton,QComboBox,QSpinBox,QListWidget {background:@input;color:@text;
            border:1px solid @border;border-radius:5px;padding:6px}
        QPushButton[toolIcon="true"] {padding:2px;min-height:30px}
        QPushButton:hover {border-color:#2084dc;background:@hover}
        QPushButton:checked,QPushButton#apply,QPushButton#primary,QPushButton#ok {
            background:#1069bb;color:white;border-color:#1069bb}
        QPushButton:disabled {color:#8291a0}
        QComboBox QAbstractItemView {background:@input;color:@text;selection-background-color:#1069bb;selection-color:white}
        QSpinBox::up-button,QSpinBox::down-button {background:#d6e1ee;border:1px solid #aabccd;width:16px}
        QListWidget::item:selected {background:#1069bb;color:white}
    """)
        .replace("@bg", theme["bg"])
        .replace("@text", theme["text"])
        .replace("@input", theme["input_bg"])
        .replace("@hover", theme["titlebar_hover"])
        .replace("@border", theme["border"])
    )
    dialog.setWindowIcon(icon("app"))


class ToolHint(QObject):
    def __init__(self, button, owner):
        super().__init__(button)
        self.owner = owner
        button.installEventFilter(self)

    def eventFilter(self, button, event):
        label = getattr(self.owner, "hint", None)
        if label is not None:
            if event.type() == QEvent.Enter:
                self.before = label.text()
                label.setText(button.toolTip())
            elif event.type() == QEvent.Leave and label.text() == button.toolTip():
                label.setText(getattr(self, "before", ""))
        return False


def decorate(owner, button, key, compact=False, hint=None, primary=False):
    label = button.text()
    button.setAccessibleName(label)
    button.setToolTip(hint or label)
    image = icon(key, "#ffffff" if primary else owner.ink)
    if not image.isNull():
        button.setIcon(image)
        button.setIconSize(QSize(22, 22) if compact else QSize(17, 17))
        if compact:
            button.setText("")
            button.setProperty("toolIcon", True)
            button.setFixedSize(36, 36)
    if hint:
        ToolHint(button, owner)
    return button
