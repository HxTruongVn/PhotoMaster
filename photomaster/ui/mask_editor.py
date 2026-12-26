"""Full-resolution alpha painting. A stroke records only tiles it touches."""

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class MaskCanvas(QWidget):
    def __init__(self, rgb, alpha, color, parent):
        super().__init__(parent)
        self.src = np.ascontiguousarray(rgb, dtype=np.uint8)
        self.base = np.asarray(alpha, dtype=np.uint8)
        self.a = self.base.copy()
        self.h, self.w = self.a.shape
        if self.src.shape != (self.h, self.w, 3):
            raise ValueError("Ảnh và mặt nạ khác kích thước.")
        self.bg = np.array(color, dtype=np.uint16)
        self.view = np.empty_like(self.src)
        self.mode = 0
        self.add = True
        self.soft = 35
        self.scale = 0
        self.origin = QPointF()
        self.pos = None
        self.pan = None
        self.last = None
        self.undo = []
        self.redo = []
        self.tiles = {}
        self.setMinimumSize(360, 220)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.refresh()

    def refresh(self, mode=None):
        if mode is not None:
            self.mode = mode
        for top in range(0, self.h, 128):
            self.compose(0, top, self.w, min(top + 128, self.h))
        self.update()

    def compose(self, x, y, r, b):
        reg = np.s_[y:b, x:r]
        a = self.a[reg][..., None].astype(np.uint16)
        if self.mode == 4:
            t = a // 2
            self.view[reg] = (self.src[reg] * (255 - t) + self.bg * t + 127) // 255
        elif self.mode == 2:
            self.view[reg] = a
        elif self.mode == 3:
            self.view[reg] = self.src[reg]
        else:
            color = self.bg
            if self.mode == 1:
                a = 128 + a // 2
                color = np.array([255, 40, 65], dtype=np.uint16)
            self.view[reg] = (self.src[reg] * a + color * (255 - a) + 127) // 255

    def fit(self):
        self.scale = min(self.width() / self.w, self.height() / self.h)
        self.origin = QPointF(
            (self.width() - self.scale * self.w) / 2, (self.height() - self.scale * self.h) / 2
        )
        self.update()

    def resizeEvent(self, event):
        self.fit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#222833"))
        image = QImage(self.view.data, self.w, self.h, self.w * 3, QImage.Format_RGB888)
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.scale < 1)
        p.drawImage(
            QRectF(self.origin.x(), self.origin.y(), self.w * self.scale, self.h * self.scale), image
        )
        if self.pos is not None and self.pan is None:
            radius = self.radius()
            p.setRenderHint(QPainter.Antialiasing)
            for color, width in [("#101820", 3), ("#ffffff", 1)]:
                p.setPen(QPen(QColor(color), width))
                p.drawEllipse(self.pos, radius, radius)
        p.end()

    def radius(self):
        return self.parentWidget().size_slider.value() / 2

    def wheelEvent(self, event):
        if self.last is not None:
            return
        pos = event.position()
        new = min(
            32,
            max(
                min(self.width() / self.w, self.height() / self.h) * 0.4,
                self.scale * 1.25 ** (event.angleDelta().y() / 120),
            ),
        )
        self.origin = pos - (pos - self.origin) * (new / self.scale)
        self.scale = new
        self.update()

    def leaveEvent(self, event):
        self.pos = None
        self.update()

    def remember(self, x, y, r, b):
        for j in range(y // 128, (b - 1) // 128 + 1):
            for i in range(x // 128, (r - 1) // 128 + 1):
                key = (i * 128, j * 128)
                if key not in self.tiles:
                    u, v = key
                    self.tiles[key] = self.a[v : v + 128, u : u + 128].copy()

    def stroke(self, pos):
        end = (pos - self.origin) / self.scale
        start = self.last if self.last is not None else end
        self.last = end
        radius = max(0.6, self.radius() / self.scale)
        n = max(
            1, math.ceil(math.hypot(end.x() - start.x(), end.y() - start.y()) / max(1, radius * 0.36))
        )
        for i in range(1, n + 1):
            pt = start + (end - start) * (i / n)
            u, v = pt.x(), pt.y()
            x, y = max(0, int(u - radius)), max(0, int(v - radius))
            r, b = min(self.w, math.ceil(u + radius)), min(self.h, math.ceil(v + radius))
            if x >= r or y >= b:
                continue
            self.remember(x, y, r, b)
            yy, xx = np.ogrid[y:b, x:r]
            d = np.hypot(xx + 0.5 - u, yy + 0.5 - v)
            t = np.clip((radius - d) / max(0.25, radius * self.soft / 100), 0, 1)
            weight = np.rint(255 * t * t * (3 - 2 * t)).astype(np.uint8)
            target = self.a[y:b, x:r]
            if self.paint_add:
                np.maximum(target, weight, out=target)
            else:
                np.minimum(target, 255 - weight, out=target)
            self.compose(x, y, r, b)
        self.update()

    def mousePressEvent(self, e):
        self.pos = e.position()
        if e.button() == Qt.MiddleButton:
            self.pan = self.pos
            self.setCursor(Qt.ClosedHandCursor)
        elif e.button() in (Qt.LeftButton, Qt.RightButton) and self.pan is None and self.mode != 3:
            self.paint_add = self.add if e.button() == Qt.LeftButton else not self.add
            self.stroke(self.pos)

    def mouseMoveEvent(self, e):
        self.pos = e.position()
        if self.pan is not None:
            self.origin += self.pos - self.pan
            self.pan = self.pos
        elif self.last is not None:
            self.stroke(self.pos)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.last is not None:
            self.stroke(e.position())
            self.last = None
            self.commit()
        self.pan = None
        self.setCursor(Qt.CrossCursor)

    def commit(self):
        if not self.tiles:
            return
        self.undo.append(self.tiles)
        self.tiles = {}
        self.redo.clear()
        while len(self.undo) > 1 and (len(self.undo) > 80 or sum(map(len, self.undo)) > 4096):
            self.undo.pop(0)
        self.update()

    def step(self, forward=False):
        if self.last is not None:
            return
        src, dst = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if not src:
            return
        tiles = src.pop()
        for (x, y), old in tiles.items():
            region = self.a[y : y + 128, x : x + 128]
            tiles[x, y] = region.copy()
            region[:] = old
            self.compose(x, y, x + 128, y + 128)
        dst.append(tiles)
        self.update()

    def reset(self):
        for y in range(0, self.h, 128):
            for x in range(0, self.w, 128):
                sl = np.s_[y : y + 128, x : x + 128]
                if not np.array_equal(self.a[sl], self.base[sl]):
                    self.remember(x, y, x + 1, y + 1)
                    self.a[sl] = self.base[sl]
        self.commit()
        self.refresh()


class MaskEditor(QDialog):
    def __init__(self, owner, rgb, alpha, color, edited=None, region=False):
        super().__init__(owner)
        self.setWindowTitle("Photo Master  •  Sửa vùng chọn")
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        self.resize(980, 720)
        self.setStyleSheet("""
          QDialog {background:#edf1f6} QLabel {color:#26364b;background:transparent}
          QPushButton,QComboBox {background:white;color:#20334d;padding:7px;border:1px solid #b9cadc;border-radius:5px}
          QPushButton:checked,QPushButton#apply {background:#1967ae;color:white}
          QPushButton:hover {border:1px solid #1786da}
        """)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.canvas = canvas = MaskCanvas(rgb, alpha, color, self)
        if edited is not None:
            canvas.a[:] = edited
            canvas.refresh()

        def button(row, label, fn):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _: fn())
            row.addWidget(b)
            return b

        group = QButtonGroup(self)
        for label, add in (
            [("+ Tô", True), ("− Bớt", False)] if region else [("+ Giữ lại", True), ("− Xóa nền", False)]
        ):
            b = button(bar, label, lambda value=add: setattr(canvas, "add", value))
            group.addButton(b)
            b.setCheckable(True)
            b.setChecked(add)
        self.mode = QComboBox()
        self.mode.addItems(["Nền đã chọn", "Phủ đỏ vùng xóa", "Mặt nạ trắng đen", "Ảnh gốc · chỉ xem"])
        if region:
            self.mode.clear()
            self.mode.addItems(["Phủ đỏ vùng tô", "Mặt nạ trắng đen", "Ảnh · chỉ xem"])
            self.mode.currentIndexChanged.connect(lambda i: canvas.refresh((4, 2, 3)[i]))
            canvas.refresh(4)
        else:
            self.mode.currentIndexChanged.connect(canvas.refresh)
        bar.addWidget(self.mode)
        bar.addStretch()
        button(bar, "Hoàn tác", canvas.step)
        button(bar, "Làm lại", lambda: canvas.step(True))
        button(bar, "Xóa vùng tô" if region else "Về mask AI", canvas.reset)
        button(bar, "Vừa khung", canvas.fit)
        tools = QHBoxLayout()
        layout.addLayout(tools)

        def slider(title, low, high, start, suffix, fn):
            label = QLabel()
            s = QSlider(Qt.Horizontal)
            s.setRange(low, high)
            s.valueChanged.connect(lambda n: label.setText(f"{title}  {n}{suffix}"))
            s.valueChanged.connect(fn)
            s.setValue(start)
            tools.addWidget(label)
            tools.addWidget(s)
            return s

        self.size_slider = slider("Cỡ cọ", 3, 180, 34, " px", lambda _: canvas.update())
        self.soft_slider = slider("Mềm viền", 0, 100, 35, "%", lambda v: setattr(canvas, "soft", v))
        layout.addWidget(canvas, 1)
        foot = QHBoxLayout()
        layout.addLayout(foot)
        foot.addWidget(QLabel("Chuột phải đảo cọ  ·  Lăn để zoom  ·  Giữ nút giữa để kéo ảnh"))
        foot.addStretch()
        button(foot, "Hủy", self.reject)
        button(foot, "Áp dụng", self.accept).setObjectName("apply")
        for seq, fn in [
            ("Ctrl+Z", canvas.step),
            ("Ctrl+Y", lambda: canvas.step(True)),
            ("Ctrl+0", canvas.fit),
        ]:
            QShortcut(seq, self, activated=fn)
