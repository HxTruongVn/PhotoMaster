"""A modal transaction. Only accepting the whole dialog publishes the stack."""

from PIL import Image
import numpy as np
from .icons import decorate, editor_style, icon
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShortcut, QImage
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QSpinBox,
    QListWidget,
    QFileDialog,
    QMessageBox,
    QCheckBox,
)
from photomaster.core.layers import adjust
from .mask_editor import MaskCanvas, install_tools


class RegionEditor(QDialog):
    def __init__(self, parent, source, stack):
        super().__init__(parent)
        self.setWindowTitle("Photo Master   ·   Lớp chỉnh vùng")
        self.resize(1080, 700)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint)
        self.source, self.stack = source, stack
        self.undo, self.redo = [], []
        self.selection = None
        self.template = None
        self.protected = None
        editor_style(self)
        layout = QHBoxLayout(self)
        rail = QVBoxLayout()
        layout.addLayout(rail)
        left = QVBoxLayout()
        layout.addLayout(left, 1)
        self.guard = False
        self.canvas = c = MaskCanvas(
            np.asarray(source), np.zeros(source.size[::-1], np.uint8), (255, 50, 45), self
        )
        c.pick_body = self.pick_body
        c.publish_tiles = self.publish_tiles
        c.reveal = lambda: self.overlay.setChecked(True)
        install_tools(self, left, c, True, rail)
        left.addWidget(c, 1)
        self.hint = QLabel(
            "Shift cộng · Alt trừ · Space kéo ảnh · Q lớp phủ · Enter khép đa giác · Esc hủy nét"
        )
        self.hint.setWordWrap(True)
        left.addWidget(self.hint)
        side = QVBoxLayout()
        layout.addLayout(side)

        def button(row, text, fn):
            btn = QPushButton(text)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _: fn())
            row.addWidget(btn)
            return btn

        def row():
            bar = QHBoxLayout()
            side.addLayout(bar)
            return bar

        side.addWidget(QLabel("<b>1   Chọn trên ảnh gốc</b>"))
        bar = row()
        from photomaster.core.body_regions import NAMES

        self.region_kind = QComboBox()
        for key, label in NAMES.items():
            self.region_kind.addItem(icon(key, self.ink), label, key)
        self.auto_button = button(bar, "Tự chọn", self.select_auto)
        bar.insertWidget(0, self.region_kind)
        self.auto_button.setToolTip("Phân vùng tự động · Lần đầu tải khoảng 16 MB")
        bar = row()
        self.select_btn = button(bar, "Tô vùng chỉnh", self.paint)
        self.guard_btn = button(bar, "Bảo vệ", lambda: self.paint(True))
        decorate(self, self.guard_btn, "protect")
        decorate(self, self.select_btn, "mask")
        self.select_btn.setCheckable(True)
        self.select_btn.setChecked(True)
        self.guard_btn.setCheckable(True)
        self.overlay = QCheckBox("Hiện vùng chỉnh · đỏ (Q)")
        self.overlay.setChecked(True)
        QShortcut("Q", self, activated=self.overlay.toggle)
        self.overlay.toggled.connect(lambda _: self.display(self.result))
        side.addWidget(self.overlay)
        side.addWidget(QLabel("<b>2   Xử lý trên lớp mới</b>"))
        bar = row()
        self.kind = QComboBox()
        self.kind.addItems(["Độ sáng", "Độ bão hòa", "Làm mịn", "Mẫu PNG"])
        bar.addWidget(self.kind)
        self.amount = QSpinBox()
        bar.addWidget(self.amount)
        self.choose = button(side, "Chọn mẫu PNG…", self.pick)
        self.kind.currentTextChanged.connect(self.setup_kind)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.preview_effect)
        self.live = QCheckBox("Xem thử hiệu ứng trước khi tạo lớp")
        self.live.setToolTip("Bấm + Tạo lớp để giữ hiệu ứng. Bản xem thử không được lưu.")
        side.addWidget(self.live)
        self.live.toggled.connect(self.toggle_preview)
        self.amount.valueChanged.connect(lambda _: self.schedule_preview())
        self.setup_kind()
        button(side, "+ Tạo lớp và xem trước", self.create_layer).setObjectName("primary")
        side.addWidget(QLabel("<b>3   Các lớp trên ảnh gốc</b>"))
        self.items = QListWidget()
        side.addWidget(self.items, 1)
        self.items.currentRowChanged.connect(self.sync)
        bar = row()
        self.show_layer = QCheckBox("Hiện")
        bar.addWidget(self.show_layer)
        self.opacity = QSpinBox()
        self.opacity.setRange(0, 100)
        self.opacity.setSuffix("%")
        self.opacity.setPrefix("Độ đục ")
        self.opacity.setKeyboardTracking(False)
        bar.addWidget(self.opacity)
        self.show_layer.clicked.connect(lambda value: self.edit(visible=value))
        self.opacity.valueChanged.connect(lambda value: self.edit(opacity=value))
        self.remove = decorate(self, button(bar, "Xóa", self.edit), "delete", True, "Xóa lớp đang chọn")
        bar = row()
        self.back = button(bar, "Hoàn tác", self.step)
        self.forward = button(bar, "Làm lại", lambda: self.step(True))
        compare = button(bar, "Giữ xem gốc", lambda: None)
        decorate(self, self.back, "undo", True, "Hoàn tác · Ctrl+Z")
        decorate(self, self.forward, "redo", True, "Làm lại · Ctrl+Y")
        decorate(self, compare, "compare")
        decorate(self, self.choose, "folder")
        compare.pressed.connect(lambda: self.display(self.source))
        compare.released.connect(lambda: self.display(self.result))
        QShortcut("Ctrl+Z", self, activated=self.step)
        QShortcut("Ctrl+Y", self, activated=lambda: self.step(True))
        bar = row()
        button(bar, "Hủy", self.reject)
        decorate(
            self, button(bar, "Áp dụng các lớp", self.accept), "apply", primary=True
        ).setObjectName("primary")
        self.refresh()
        c.setFocus()

    def pick_body(self, x, y, op):
        self.select_auto((x, y), op)

    def select_auto(self, point=None, op=None):
        import threading
        from PySide6.QtWidgets import QProgressDialog
        from photomaster.core.body_regions import analyze
        from photomaster.core.body_regions import NAMES

        session = self.parentWidget().session
        key = self.stack.identity
        cached = getattr(session, "analysis", None)
        if cached is None or cached[0] != key:
            rgb, lm = session.preview, session.landmarks
            result = []

            def worker():
                try:
                    result.append(analyze(rgb, lm))
                except Exception as exc:
                    result.append(exc)

            wait = QProgressDialog("Đang nhận diện · Lần đầu tải khoảng 16 MB…", "Hủy", 0, 0, self)
            wait.setWindowTitle("Tự chọn vùng")
            timer = QTimer(wait)
            timer.timeout.connect(lambda: wait.accept() if result else None)
            timer.start(60)
            threading.Thread(target=worker, daemon=True).start()
            wait.exec()
            timer.stop()
            wait.deleteLater()
            if not result:
                return
            if isinstance(result[0], Exception):
                QMessageBox.warning(self, "Chưa phân vùng được", str(result[0]))
                return
            session.analysis = (key, result[0])
        regions = session.analysis[1]
        name = self.region_kind.currentData()

        def lookup(key):
            mask = regions.mask(key, self.source.size)
            return session.automatic.warp_mask(mask) if session.automatic else mask

        if point is not None:
            score = 0
            # Use compact analysis masks unless the displayed source has been warped.
            for key in ("left", "right", "hair", "face", "neck", "clothes", "background"):
                a = regions.masks[key]
                if session.automatic and session.automatic.warp:
                    a = np.asarray(session.automatic.warp_mask(Image.fromarray(a)))
                value = int(
                    a[
                        point[1] * a.shape[0] // self.source.height,
                        point[0] * a.shape[1] // self.source.width,
                    ]
                )
                if value > score:
                    score, name = value, key
            if score < 64:
                self.hint.setText("Chưa rõ bộ phận. Bấm sâu hơn vào vùng hoặc dùng Lasso.")
                return
            self.region_kind.setCurrentIndex(self.region_kind.findData(name))
        mask = lookup(name)
        if not mask.getbbox():
            QMessageBox.information(self, "Tự chọn", "Chưa nhận diện được vùng này. Hãy dùng cọ.")
            return
        self.paint(name == "protect" or (point is not None and self.guard))
        self.canvas.apply_mask(
            mask, op or ("add" if self.guard else self.canvas.operation_box.currentData())
        )
        self.hint.setText("Đã chọn " + NAMES[name] + " · Alt trừ · Shift cộng · Q lớp phủ")
        if regions.warnings:
            self.hint.setText(self.hint.text() + " · " + " · ".join(regions.warnings))

    def use_ps_selection(self, mask):
        self.restore_masks(mask, self.protected)
        self.setWindowTitle("Photo Master · Vùng chọn từ Photoshop")
        self.kind.addItem("Sao chép vùng")
        self.kind.setCurrentText("Sao chép vùng")
        self.create_layer()
        self.kind.setCurrentIndex(0)
        self.overlay.setChecked(True)
        self.select_btn.setText("Sửa mask PS ✓")

    def restore_masks(self, selection, protected):
        self.selection, self.protected = selection, protected
        self.load_target(False)
        if selection:
            self.select_btn.setText("Tô vùng chỉnh ✓")
        if protected:
            self.guard_btn.setText("Bảo vệ ✓")

    def setup_kind(self):
        kind = self.kind.currentText()
        self.choose.setVisible(kind == "Mẫu PNG")
        self.amount.setVisible(kind not in ("Mẫu PNG", "Sao chép vùng"))
        self.amount.setRange(1 if kind == "Làm mịn" else -100, 100)
        self.amount.setValue(20)
        self.amount.setSuffix(" × 0,1 px" if kind == "Làm mịn" else "%")
        self.schedule_preview()

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "Mẫu áo tách nền", "", "PNG (*.png)")
        if not path:
            return
        try:
            with Image.open(path, formats=["PNG"]) as image:
                rgba = image.convert("RGBA")
                if not rgba.getbbox():
                    raise ValueError("Mẫu trống.")
                self.template = rgba.crop(rgba.getbbox())
            self.choose.setText("Đã chọn PNG · Đổi mẫu…")
            self.schedule_preview()
            self.choose.setToolTip(path)
        except Exception as e:
            QMessageBox.warning(self, "Mẫu PNG", str(e))

    def load_target(self, guard):
        c = self.canvas
        c.cancel_path()
        self.guard = guard
        mask = self.protected if guard else self.selection
        c.a[:] = np.asarray(mask) if mask is not None else 0
        c.bg[:] = (0, 195, 248) if guard else (255, 50, 45)
        self.guard_btn.setChecked(guard)
        self.select_btn.setChecked(not guard)
        self.overlay.setText("Hiện vùng bảo vệ · xanh (Q)" if guard else "Hiện vùng chỉnh · đỏ (Q)")
        if self.overlay.isChecked():
            self.display(self.result)
        else:
            self.overlay.setChecked(True)
        c.setFocus()

    def paint(self, guard=False):
        self.load_target(guard)

    def save_target(self):
        # Own the committed copy. Undo tiles and the input session must stay independent.
        mask = Image.fromarray(self.canvas.a).copy()
        if not mask.getbbox():
            mask = None
        if self.guard:
            self.protected = mask
        else:
            self.selection = mask
        self.guard_btn.setText("Bảo vệ ✓" if self.protected else "Bảo vệ")
        self.select_btn.setText("Vùng chỉnh ✓" if self.selection else "Vùng chỉnh")

    def push(self, entry):
        self.undo.append(entry)
        self.redo.clear()
        while len(self.undo) > 1 and (
            len(self.undo) > 40 or sum(len(v) for k, v in self.undo if k is not None) > 4096
        ):
            self.undo.pop(0)
        self.back.setEnabled(True)
        self.forward.setEnabled(False)

    def publish_tiles(self, tiles):
        self.save_target()
        self.push((self.guard, tiles))
        self.canvas.outline()

    def create_layer(self):
        if self.canvas.points:
            self.canvas.finish_path()
        try:
            if self.selection is None:
                raise ValueError("Hãy tô vùng chỉnh.")
            kind = self.kind.currentText()
            if kind == "Mẫu PNG" and self.template is None:
                raise ValueError("Hãy chọn mẫu PNG.")
            op = adjust(kind, self.amount.value(), self.template)
            new = self.stack.add(self.result, self.selection, kind, op, self.protected)
            self.overlay.setChecked(False)
            self.publish(new, 0)
        except Exception as e:
            QMessageBox.warning(self, "Chưa tạo lớp", str(e))

    def edit(self, **changes):
        row = self.items.currentRow()
        if row >= 0:
            self.publish(self.stack.update(len(self.stack.layers) - 1 - row, **changes), row)

    def publish(self, new, row):
        self.push((None, self.stack))
        self.live.setChecked(False)
        self.stack = new
        self.refresh(row)

    def step(self, forward=False):
        src, dst = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if self.canvas.points or self.canvas.last is not None:
            self.canvas.cancel_path()
        elif src:
            guard, item = src.pop()
            if guard is None:
                dst.append((None, self.stack))
                self.stack = item
                self.refresh()
            else:
                self.load_target(guard)
                self.canvas.swap(item)
                self.canvas.outline()
                self.save_target()
                dst.append((guard, item))
                self.back.setEnabled(bool(self.undo))
                self.forward.setEnabled(bool(self.redo))

    def sync(self, row):
        for ctrl in (self.show_layer, self.opacity, self.remove):
            ctrl.setEnabled(row >= 0)
        if row < 0:
            return
        layer = self.stack.layers[-1 - row]
        self.show_layer.setChecked(layer.visible)
        self.opacity.blockSignals(True)
        self.opacity.setValue(layer.opacity)
        self.opacity.blockSignals(False)

    def refresh(self, row=0):
        self.items.clear()
        for layer in reversed(self.stack.layers):
            self.items.addItem(f"{layer.name}   {layer.opacity}%")
            item = self.items.item(self.items.count() - 1)
            image = icon("visible" if layer.visible else "hidden", self.ink)
            if image.isNull():
                item.setText(("Hiện" if layer.visible else "Ẩn") + " · " + item.text())
            else:
                item.setIcon(image)
            item.setToolTip("Đang hiện" if layer.visible else "Đang ẩn")
        self.items.setCurrentRow(min(row, self.items.count() - 1))
        self.sync(self.items.currentRow())
        self.back.setEnabled(bool(self.undo))
        self.forward.setEnabled(bool(self.redo))
        self.stack, self.result = self.stack.replay(self.source)
        self.display(self.result)

    def display(self, image):
        if self.overlay.isChecked() or image is self.source:
            self.preview_timer.stop()
            self.canvas.effect = None
            if self.overlay.isChecked():
                self.live.setChecked(False)
        else:
            self.schedule_preview()
        if image is not getattr(self, "shown", None):
            self.shown = image
            self.canvas.src = np.array(image)
        self.canvas.refresh(3 if image is self.source else 4 if self.overlay.isChecked() else 5)
        self.canvas.outline()

    def toggle_preview(self, on):
        if on:
            self.overlay.setChecked(False)
        self.schedule_preview()

    def schedule_preview(self):
        self.preview_timer.stop()
        self.canvas.effect = None
        self.canvas.update()
        if self.live.isChecked():
            self.preview_timer.start(100)

    def preview_effect(self):
        from photomaster.core.layers import LayerStack

        if not self.selection or not self.live.isChecked() or self.canvas.mode != 5:
            return
        kind = self.kind.currentText()
        if kind == "Mẫu PNG" and self.template is None:
            return
        # This disposable preview must not enter the full-resolution layer stack.
        image = self.result
        if max(image.size) > 1024:
            from PIL import ImageOps

            image = ImageOps.contain(image, (1024, 1024), Image.Resampling.BILINEAR)
        mask = self.selection.resize(image.size, Image.Resampling.BILINEAR)
        guard = self.protected.resize(image.size, Image.Resampling.NEAREST) if self.protected else None
        amount = self.amount.value()
        if kind == "Làm mịn":
            amount *= image.width / self.result.width
        try:
            trial = LayerStack(self.stack.identity, image.size).add(
                image, mask, kind, adjust(kind, amount, self.template), guard
            )
            frame = trial.compose(image)
        except ValueError as exc:
            self.hint.setText(str(exc))
            return
        self.canvas.effect = QImage(
            frame.tobytes(), frame.width, frame.height, frame.width * 3, QImage.Format_RGB888
        ).copy()
        self.canvas.update()
