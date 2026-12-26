"""A modal transaction. Only accepting the whole dialog publishes the stack."""

from PIL import Image, ImageOps
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QShortcut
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
from .mask_editor import MaskEditor


class RegionEditor(QDialog):
    def __init__(self, parent, source, stack):
        super().__init__(parent)
        self.setWindowTitle("Photo Master   ·   Lớp chỉnh vùng")
        self.resize(920, 650)
        self.source, self.stack = source, stack
        self.undo, self.redo = [], []
        self.selection = None
        self.template = None
        self.protected = None
        self.setStyleSheet(
            "QDialog{background:#edf2f7;color:#20334d} QLabel,QCheckBox{color:#20334d} QPushButton,QComboBox,QSpinBox,QListWidget{background:white;color:#20334d;border:1px solid #bacbdd;border-radius:5px;padding:6px} QPushButton:hover{border-color:#126bbd} QPushButton#primary{background:#126bbd;color:white} QPushButton:disabled{color:#8291a0}"
        )
        layout = QHBoxLayout(self)
        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(320, 280)
        self.view.setStyleSheet("background:#222833")
        self.view.setScaledContents(False)
        from PySide6.QtWidgets import QSizePolicy

        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        layout.addWidget(self.view, 1)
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
            self.region_kind.addItem(label, key)
        self.auto_button = button(bar, "Tự chọn", self.select_auto)
        bar.insertWidget(0, self.region_kind)
        self.auto_button.setToolTip("Phân vùng tự động · Lần đầu tải khoảng 16 MB")
        bar = row()
        self.select_btn = button(bar, "Tô vùng chỉnh", self.paint)
        self.guard_btn = button(bar, "Bảo vệ", lambda: self.paint(True))
        self.overlay = QCheckBox("Xem vùng chọn màu đỏ")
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
        self.remove = button(bar, "Xóa", self.edit)
        bar = row()
        self.back = button(bar, "Hoàn tác", self.step)
        self.forward = button(bar, "Làm lại", lambda: self.step(True))
        compare = button(bar, "Giữ xem gốc", lambda: None)
        compare.pressed.connect(lambda: self.display(self.source))
        compare.released.connect(lambda: self.display(self.result))
        QShortcut("Ctrl+Z", self, activated=self.step)
        QShortcut("Ctrl+Y", self, activated=lambda: self.step(True))
        bar = row()
        button(bar, "Hủy", self.reject)
        button(bar, "Áp dụng các lớp", self.accept).setObjectName("primary")
        self.refresh()

    def select_auto(self):
        import threading
        from PySide6.QtWidgets import QProgressDialog
        from PySide6.QtCore import QTimer
        from photomaster.core.body_regions import analyze
        from PIL import ImageChops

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
        mask = regions.mask(name, self.source.size)
        if session.automatic:
            mask = session.automatic.warp_mask(mask)
        if not mask.getbbox():
            QMessageBox.information(
                self, "Tự chọn", "Chưa nhận diện được vùng này. Hãy kiểm tra ảnh hoặc dùng cọ."
            )
            return
        if name == "protect":
            self.protected = mask if self.protected is None else ImageChops.lighter(mask, self.protected)
            self.guard_btn.setText("Bảo vệ ✓")
            self.paint(True)
            return
        self.selection = mask
        self.select_btn.setText("Sửa vùng ✓")
        self.overlay.setChecked(True)
        self.display(self.result)
        if regions.warnings:
            QMessageBox.information(self, "Kiểm tra vùng tô", " · ".join(regions.warnings))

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
            self.choose.setToolTip(path)
        except Exception as e:
            QMessageBox.warning(self, "Mẫu PNG", str(e))

    def paint(self, guard=False):
        old = self.protected if guard else self.selection
        dlg = MaskEditor(
            self,
            np.asarray(self.result),
            np.zeros(self.source.size[::-1], np.uint8),
            (255, 50, 65),
            None if old is None else np.asarray(old),
            region=True,
        )
        dlg.setWindowTitle("Tô vùng bảo vệ" if guard else "Tô vùng chỉnh")
        if dlg.exec():
            mask = Image.fromarray(dlg.canvas.a).copy()
            if not mask.getbbox():
                mask = None
            if guard:
                self.protected = mask
                self.guard_btn.setText("Bảo vệ ✓" if mask else "Bảo vệ")
            else:
                self.selection = mask
                self.select_btn.setText("Tô vùng chỉnh ✓" if mask else "Tô vùng chỉnh")
        self.display(self.result)
        dlg.deleteLater()

    def create_layer(self):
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
        self.undo = (self.undo + [self.stack])[-20:]
        self.redo.clear()
        self.stack = new
        self.refresh(row)

    def step(self, forward=False):
        src, dst = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if src:
            dst.append(self.stack)
            self.stack = src.pop()
            self.refresh()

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
            self.items.addItem(f"{'●' if layer.visible else '○'}   {layer.name}   {layer.opacity}%")
        self.items.setCurrentRow(min(row, self.items.count() - 1))
        self.sync(self.items.currentRow())
        self.back.setEnabled(bool(self.undo))
        self.forward.setEnabled(bool(self.redo))
        self.stack, self.result = self.stack.replay(self.source)
        self.display(self.result)

    def display(self, image):
        w, h = self.view.width(), self.view.height()
        small = ImageOps.contain(image, (max(1, w), max(1, h)), Image.Resampling.BILINEAR)
        if image is self.result and self.overlay.isChecked() and self.selection is not None:
            mask = self.selection.resize(small.size, Image.Resampling.BILINEAR)
            small = Image.composite(
                Image.new("RGB", small.size, (255, 50, 45)), small, mask.point(lambda v: v // 2)
            )
        buf = small.tobytes()
        self.view.setPixmap(
            QPixmap.fromImage(QImage(buf, *small.size, small.width * 3, QImage.Format_RGB888).copy())
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "result"):
            self.display(self.result)
