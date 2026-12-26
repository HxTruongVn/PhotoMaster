"""Reusable segmented control and Qt worker signals."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QWidget,
)


class UiSignals(QObject):
    call = Signal(object, object)
    delayed_call = Signal(int, object, object)


class SegmentedButtonGroup(QWidget):
    currentTextChanged = Signal(str)

    def __init__(self, values, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons = {}
        for value in values:
            btn = QPushButton(value)
            btn.setObjectName("segBtn")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, v=value: self._on_click(v))
            layout.addWidget(btn)
            self._group.addButton(btn)
            self._buttons[value] = btn
        self._current = values[0]
        self._buttons[values[0]].setChecked(True)

    def _on_click(self, value):
        if self._current != value:
            self._current = value
            self.currentTextChanged.emit(value)

    def currentText(self):
        return self._current
