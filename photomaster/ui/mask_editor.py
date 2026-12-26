"""Full-resolution alpha painting. A stroke records only tiles it touches."""

import math

import numpy as np
import cv2
from photomaster.core.selection import combine, contiguous, refine
from .icons import decorate, editor_style
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QShortcut, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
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
        self.effect = None
        self.edge = None
        self.mode = 0
        self.add = True
        self.soft = 35
        self.scale = 0
        self.origin = QPointF()
        self.pos = None
        self.pan = None
        self.tool = "brush"
        self.space = False
        self.points = []
        self.op = "add"
        self.intersection = None
        self.setFocusPolicy(Qt.StrongFocus)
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
        elif self.mode in (3, 5):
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

    def outline(self):
        self.edge = None
        if self.mode != 4:
            return
        factor = min(1, 1200 / max(self.w, self.h))
        size = (max(1, round(self.w * factor)), max(1, round(self.h * factor)))
        small = cv2.resize(self.a, size, interpolation=cv2.INTER_NEAREST)
        _, binary = cv2.threshold(small, 127, 255, cv2.THRESH_BINARY)
        edge = cv2.subtract(binary, cv2.erode(binary, np.ones((3, 3), np.uint8), borderValue=0))
        if edge.any():
            rgba = np.zeros((*edge.shape, 4), np.uint8)
            y, x = np.nonzero(edge)
            rgba[y, x, :3] = (((x + y) // 5 % 2) * 255)[:, None]
            rgba[:, :, 3] = edge
            self.edge = QImage(rgba.data, *size, size[0] * 4, QImage.Format_RGBA8888).copy()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#222833"))
        image = QImage(self.view.data, self.w, self.h, self.w * 3, QImage.Format_RGB888)
        if self.effect is not None:
            image = self.effect
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.scale < 1)
        p.drawImage(
            QRectF(self.origin.x(), self.origin.y(), self.w * self.scale, self.h * self.scale), image
        )
        if self.mode == 4 and self.edge is not None and self.last is None:
            p.drawImage(
                QRectF(self.origin.x(), self.origin.y(), self.w * self.scale, self.h * self.scale),
                self.edge,
            )
        if self.points:
            path = QPolygonF(
                [self.origin + QPointF(x + 0.5, y + 0.5) * self.scale for x, y in self.points]
            )
            if self.pos is not None:
                path.append(self.pos)
            p.setPen(QPen(QColor("#172435"), 3))
            p.drawPolyline(path)
            p.setPen(QPen(Qt.white, 1, Qt.DashLine))
            p.drawPolyline(path)
        if self.pos is not None and self.pan is None and self.tool in ("brush", "erase"):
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
        self.zoom_at(event.position(), event.angleDelta().y() / 120)

    def zoom_at(self, pos, steps):
        new = min(
            32,
            max(
                min(self.width() / self.w, self.height() / self.h) * 0.4,
                self.scale * 1.25**steps,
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
            if self.op != "intersect":
                self.remember(x, y, r, b)
            yy, xx = np.ogrid[y:b, x:r]
            d = np.hypot(xx + 0.5 - u, yy + 0.5 - v)
            t = np.clip((radius - d) / max(0.25, radius * self.soft / 100), 0, 1)
            weight = np.rint(255 * t * t * (3 - 2 * t)).astype(np.uint8)
            if self.op == "intersect":
                target = self.intersection[y:b, x:r]
                np.maximum(target, weight, out=target)
                continue
            target = self.a[y:b, x:r]
            if self.paint_add:
                np.maximum(target, weight, out=target)
            else:
                np.minimum(target, 255 - weight, out=target)
            self.compose(x, y, r, b)
        self.update()

    def change_tool(self, tool):
        self.cancel_path()
        self.tool = tool
        self.show_options(tool)
        self.setCursor(Qt.OpenHandCursor if tool == "hand" else Qt.CrossCursor)
        self.add = tool != "erase"
        self.setFocus()
        self.update()

    def point(self, pos):
        p = (pos - self.origin) / self.scale
        return math.floor(p.x()), math.floor(p.y())

    def operation(self, e):
        mods = e.modifiers()
        shift, alt = bool(mods & Qt.ShiftModifier), bool(mods & Qt.AltModifier)
        if shift and alt:
            return "intersect"
        if alt:
            return "subtract"
        if e.button() == Qt.RightButton:
            return "add" if self.tool == "erase" else "subtract"
        if shift:
            return "add"
        if self.tool in ("brush", "erase"):
            return "add" if self.add else "subtract"
        return self.operation_box.currentData()

    def apply_mask(self, mask, op="new"):
        new = combine(self.a, np.asarray(mask, dtype=np.uint8), op)
        for y in range(0, self.h, 128):
            for x in range(0, self.w, 128):
                sl = np.s_[y : y + 128, x : x + 128]
                if not np.array_equal(self.a[sl], new[sl]):
                    self.remember(x, y, x + 1, y + 1)
                    self.a[sl] = new[sl]
                    self.compose(x, y, x + 128, y + 128)
        self.commit()

    def cancel_path(self):
        self.intersection = None
        self.points = []
        if self.tiles:
            self.swap(self.tiles)
            self.tiles = {}
        self.last = None
        self.update()

    def finish_path(self):
        points, self.points = self.points, []
        self.update()
        if not points:
            return
        if self.tool in ("quick", "wand"):
            mask = contiguous(self.src, points, self.tolerance.value(), self.tool == "quick")
        else:
            if len(set(points)) < 3:
                return
            mask = np.zeros_like(self.a)
            cv2.fillPoly(mask, [np.array(points, np.int32)], 255, lineType=cv2.LINE_AA)
        self.apply_mask(mask, self.op)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space:
            self.space = True
            self.setCursor(Qt.OpenHandCursor)
        elif e.key() == Qt.Key_Escape and (self.points or self.last is not None):
            self.cancel_path()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.points:
            self.finish_path()
        elif e.key() == Qt.Key_Backspace and self.points:
            self.points.pop()
            self.update()
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.space = False
            self.setCursor(Qt.OpenHandCursor if self.tool == "hand" else Qt.CrossCursor)
        else:
            super().keyReleaseEvent(e)

    def focusOutEvent(self, e):
        self.space = False
        self.pan = None
        self.setCursor(Qt.OpenHandCursor if self.tool == "hand" else Qt.CrossCursor)
        super().focusOutEvent(e)

    def mousePressEvent(self, e):
        self.setFocus()
        self.pos = e.position()
        if e.button() == Qt.MiddleButton or self.space or self.tool == "hand":
            self.pan = self.pos
            self.setCursor(Qt.ClosedHandCursor)
            return
        if (
            self.last is not None
            or self.mode == 3
            or self.pan is not None
            or e.button() not in (Qt.LeftButton, Qt.RightButton)
        ):
            return
        x, y = self.point(self.pos)
        if not (0 <= x < self.w and 0 <= y < self.h):
            return
        if not self.points:
            self.op = self.operation(e)
        if self.tool == "zoom":
            self.zoom_at(
                self.pos, -1 if e.modifiers() & Qt.AltModifier or e.button() == Qt.RightButton else 1
            )
            return
        if self.tool == "body":
            self.pick_body(x, y, self.op)
            return
        if self.mode == 5:
            self.reveal()
        if self.tool in ("brush", "erase"):
            if self.op == "intersect":
                self.intersection = np.zeros_like(self.a)
            self.paint_add = self.op != "subtract"
            self.stroke(self.pos)
        else:
            self.points.append((x, y))
            if self.tool == "wand":
                self.finish_path()
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.tool == "polygon" and self.points:
            self.points.append(self.point(e.position()))
            self.finish_path()
        else:
            self.mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.pos = e.position()
        if self.pan is not None:
            self.origin += self.pos - self.pan
            self.pan = self.pos
        elif self.last is not None:
            self.stroke(self.pos)
        elif self.points and self.tool != "polygon":
            self.points.append(self.point(self.pos))
        self.update()

    def mouseReleaseEvent(self, e):
        if self.pan is not None:
            self.pan = None
            self.setCursor(Qt.OpenHandCursor if self.tool == "hand" else Qt.CrossCursor)
            return
        if self.last is not None:
            self.stroke(e.position())
            self.last = None
            if self.op == "intersect":
                # The brush weights were collected independently of the old mask.
                self.apply_mask(self.intersection, "intersect")
                self.intersection = None
            else:
                self.commit()
        elif self.points and self.tool != "polygon":
            self.points.append(self.point(e.position()))
            self.finish_path()

    def commit(self):
        if not self.tiles:
            return
        if hasattr(self, "publish_tiles"):
            tiles, self.tiles = self.tiles, {}
            self.publish_tiles(tiles)
            self.update()
            return
        self.undo.append(self.tiles)
        self.tiles = {}
        self.redo.clear()
        while len(self.undo) > 1 and (len(self.undo) > 80 or sum(map(len, self.undo)) > 4096):
            self.undo.pop(0)
        self.update()

    def step(self, forward=False):
        if self.points or self.last is not None:
            self.cancel_path()
            return
        src, dst = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if not src:
            return
        tiles = src.pop()
        self.swap(tiles)
        dst.append(tiles)

    def swap(self, tiles):
        for (x, y), old in tiles.items():
            region = self.a[y : y + 128, x : x + 128]
            tiles[x, y] = region.copy()
            region[:] = old
            self.compose(x, y, x + 128, y + 128)
        self.update()

    def reset(self):
        self.cancel_path()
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
        editor_style(self)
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
        decorate(self, button(bar, "Hoàn tác", canvas.step), "undo", True, "Hoàn tác · Ctrl+Z")
        decorate(
            self, button(bar, "Làm lại", lambda: canvas.step(True)), "redo", True, "Làm lại · Ctrl+Y"
        )
        button(bar, "Xóa vùng tô" if region else "Về mask AI", canvas.reset)
        decorate(self, button(bar, "Vừa khung", canvas.fit), "fit", True, "Vừa khung · Ctrl+0")
        install_tools(self, layout, canvas)
        layout.addWidget(canvas, 1)
        foot = QHBoxLayout()
        layout.addLayout(foot)
        self.hint = QLabel("Shift cộng · Alt trừ · Space kéo ảnh · Q đổi mặt nạ")
        foot.addWidget(self.hint)
        foot.addStretch()
        button(foot, "Hủy", self.reject)
        decorate(self, button(foot, "Áp dụng", self.accept), "apply", primary=True).setObjectName(
            "apply"
        )
        QShortcut("Ctrl+Z", self, activated=canvas.step)
        QShortcut("Ctrl+Y", self, activated=lambda: canvas.step(True))
        QShortcut(
            "Q", self, activated=lambda: self.mode.setCurrentIndex(0 if self.mode.currentIndex() else 1)
        )
        canvas.setFocus()


def install_tools(owner, layout, canvas, body=False, rail=None):
    def row():
        bar = QHBoxLayout()
        layout.addLayout(bar)
        return bar

    def button(bar, label, fn):
        b = QPushButton(label)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _: fn())
        bar.addWidget(b)
        return b

    bar = rail if rail is not None else row()
    tools = QButtonGroup(owner)
    choices = [
        ("brush", "Cọ", "B"),
        ("erase", "Tẩy", "E"),
        ("lasso", "Lasso", "L"),
        ("polygon", "Đa giác", "Shift+L"),
        ("wand", "Đũa thần", "W"),
        ("quick", "Quét nhanh", "Shift+W"),
    ]
    if body:
        choices.insert(0, ("body", "Bộ phận", "A"))
    choices.extend([("hand", "Bàn tay", "H"), ("zoom", "Thu phóng", "Z")])
    tips = {
        "brush": "Tô thêm vùng giữ",
        "erase": "Xóa bớt vùng giữ",
        "lasso": "Kéo để khoanh vùng tự do",
        "polygon": "Bấm từng đỉnh, Enter để khép",
        "body": "Bấm vào bộ phận cần chọn",
        "wand": "Bấm vào mảng màu liền nhau",
        "quick": "Kéo qua các màu cần chọn",
        "hand": "Kéo để di chuyển ảnh",
        "zoom": "Bấm phóng to, Alt + bấm để thu nhỏ",
    }
    for tool, label, key in choices:
        b = button(
            bar,
            label,
            lambda t=tool: canvas.change_tool(t),
        )
        decorate(owner, b, tool, True, f"{label} ({key}) · {tips[tool]}")
        b.setProperty("toolKey", tool)
        b.setCheckable(True)
        tools.addButton(b)
        b.setChecked(tool == "brush")
        QShortcut(key, owner, activated=b.click)
    if rail is None:
        bar.addStretch()
    if rail is not None:
        rail.addStretch()
        bar = row()
    canvas.operation_box = QComboBox()
    for op, label in [("add", "Cộng"), ("new", "Chọn mới"), ("subtract", "Trừ"), ("intersect", "Giao")]:
        canvas.operation_box.addItem(label, op)
    canvas.operation_box.setToolTip(
        "Lasso, đũa thần và chọn nhanh. Shift cộng, Alt trừ, Shift+Alt giao."
    )
    bar.addWidget(canvas.operation_box)

    def number(label, low, high, value, suffix=""):
        n = QSpinBox()
        n.setRange(low, high)
        n.setValue(value)
        n.setSuffix(suffix)
        n.setPrefix(label + " ")
        bar.addWidget(n)
        return n

    owner.size_slider = number("Cọ", 1, 500, 34, " px")
    owner.size_slider.valueChanged.connect(lambda _: canvas.update())
    owner.soft_slider = number("Mềm", 0, 100, 35, "%")
    owner.soft_slider.valueChanged.connect(lambda v: setattr(canvas, "soft", v))
    canvas.tolerance = number("Dung sai", 0, 255, 22)
    canvas.tolerance.setToolTip("Độ lệch màu RGB cho Đũa thần và Quét nhanh")
    context = QLabel()
    bar.addWidget(context)

    def show_options(tool):
        brush = tool in ("brush", "erase")
        owner.size_slider.setVisible(brush)
        owner.soft_slider.setVisible(brush)
        canvas.tolerance.setVisible(tool in ("quick", "wand"))
        canvas.operation_box.setVisible(not brush and tool not in ("hand", "zoom"))
        context.setText(tips[tool])
        context.setVisible(tool in ("zoom", "hand", "polygon", "lasso", "body"))

    canvas.show_options = show_options
    show_options(canvas.tool)
    bar = row()
    effect = QComboBox()
    for action, label in [
        ("feather", "Mờ biên"),
        ("expand", "Nới vùng"),
        ("contract", "Thu vùng"),
        ("smooth", "Làm mượt"),
    ]:
        effect.addItem(label, action)
    bar.addWidget(effect)
    radius = number("Bán kính", 1, 32, 3, " px")

    def apply(fn):
        if canvas.mode == 3:
            return
        canvas.cancel_path()
        if canvas.mode == 5:
            canvas.reveal()
        canvas.apply_mask(fn(canvas.a))
        canvas.setFocus()

    clear = lambda: apply(np.zeros_like)
    invert = lambda: apply(np.bitwise_not)
    button(bar, "Chỉnh biên", lambda: apply(lambda a: refine(a, effect.currentData(), radius.value())))
    button(bar, "Đảo", invert).setToolTip("Ctrl+Shift+I")
    button(bar, "Bỏ chọn", clear).setToolTip("Ctrl+D")
    if body:
        decorate(owner, button(bar, "Vừa ảnh", canvas.fit), "fit", True, "Vừa khung · Ctrl+0")
    for key, fn in [
        ("Ctrl+D", clear),
        ("Ctrl+Shift+I", invert),
        ("Ctrl+0", canvas.fit),
        ("[", lambda: owner.size_slider.setValue(owner.size_slider.value() - 5)),
        ("]", lambda: owner.size_slider.setValue(owner.size_slider.value() + 5)),
    ]:
        QShortcut(key, owner, activated=fn)
