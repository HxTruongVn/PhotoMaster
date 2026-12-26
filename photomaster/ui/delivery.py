from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QSpinBox,
    QLabel,
    QPushButton,
    QMessageBox,
)

from photomaster.core.presets import output_spec


def download_model(w):
    from .automatic_tools import work
    from photomaster.core.matting import install

    if (
        QMessageBox.question(
            w,
            "MODNet",
            "Tải MODNet (~26 MB) từ Hugging Face và cài ONNX Runtime vào môi trường ứng dụng nếu thiếu? Sau khi tải, sẽ chọn Tự động · Phối hợp. Ảnh được xử lý trên máy.",
        )
        != QMessageBox.Yes
    ):
        return
    try:
        work(w, "Đang chuẩn bị MODNet và kiểm tra mô hình…", install, cancellable=False)
    except Exception as exc:
        QMessageBox.warning(w, "Không thể cài MODNet", str(exc))
        return
    if w.cut_engine.currentData() == 3:
        w._schedule_preview()
    else:
        w.cut_engine.setCurrentIndex(w.cut_engine.findData(3))
    QMessageBox.information(
        w, "MODNet", "Đã chọn Tự động · Phối hợp. Có thể chọn MODNet riêng trong Mô hình."
    )


class OutputDialog(QDialog):
    def __init__(self, w):
        super().__init__(w)
        self.setWindowTitle("Ảnh số")
        self.owner = w
        form = QFormLayout(self)
        self.info = QLabel()
        form.addRow(self.info)
        self.kb = QSpinBox()
        self.kb.setRange(0, 50000)
        self.kb.setSpecialValueText("Không tạo bản Digital")
        self.floor = QSpinBox()
        self.floor.setRange(1, 98)
        self.floor.setValue(75)
        self.floor.setEnabled(False)
        self.kb.valueChanged.connect(lambda v: self.floor.setEnabled(v > 0))
        form.addRow("Giới hạn JPEG (KB)", self.kb)
        form.addRow("Chất lượng tối thiểu", self.floor)
        form.addRow(QLabel("Đặt giới hạn để lưu thêm JPEG trong thư mục Digital."))
        close = QPushButton("Đóng")
        close.clicked.connect(self.accept)
        form.addRow(close)

    def values(self):
        return dict(kb=self.kb.value(), floor=self.floor.value())

    def restore(self, d):
        if not isinstance(d, dict):
            return
        for k, b in (("kb", self.kb), ("floor", self.floor)):
            v = d.get(k)
            if type(v) is int and b.minimum() <= v <= b.maximum():
                b.setValue(v)

    def showEvent(self, event):
        super().showEvent(event)
        try:
            data = self.owner._read_controls()
            spec = output_spec(data)
            self.info.setText(f"Ảnh chính   {spec['w']} × {spec['h']} px   ·   {data['target_dpi']} DPI")
        except (ValueError, OverflowError):
            self.info.setText("Kiểm tra lại khổ ảnh và DPI")
