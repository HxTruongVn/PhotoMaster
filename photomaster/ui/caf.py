"""Inline settings for the current frame. No separate input or export path."""

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QMessageBox,
    QWidget,
    QHBoxLayout,
    QSizePolicy,
)
from photomaster.caf.engines import ENGINES


def normalize(local, saved):
    d = saved if isinstance(saved, dict) else {}
    engine = d.get("engine")
    if not isinstance(engine, str) or engine not in ENGINES or (local and engine == "photoshop"):
        engine = "telea" if local else "photoshop"

    def value(key, default, maximum):
        n = d.get(key)
        return n if type(n) in (int, float) and 0 <= n <= maximum else default

    overlap = value("overlap", 1, 10)
    return dict(engine=engine, overlap=overlap, feather=value("feather", 0, min(5, overlap)))


def restore(w, saved):
    cfg = normalize(w.local, saved)
    w.caf_engine.setCurrentIndex(w.caf_engine.findData(cfg["engine"]))
    w.caf_overlap.setValue(cfg["overlap"])
    w.caf_feather.setValue(cfg["feather"])


def install(w):
    from .automatic_tools import work
    from photomaster.caf.lama import install as download

    if (
        QMessageBox.question(
            w, "Big-LaMa", "Tải mô hình khoảng 209 MB và cài ONNX Runtime nếu thiếu?"
        )
        != QMessageBox.Yes
    ):
        return
    try:
        work(w, "Đang kiểm tra và tải Big-LaMa…", download, cancellable=False)
        w.set_status("Big-LaMa đã sẵn sàng.", "green")
    except Exception as exc:
        QMessageBox.warning(w, "Big-LaMa", str(exc))


def attach(w, right):
    from .layout import row, button

    w.caf_engine = QComboBox()
    for key, name in ENGINES.items():
        if key != "photoshop" or not w.local:
            w.caf_engine.addItem(name, key)
    w.caf_engine.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    w.caf_engine.setToolTip("Bộ xử lý khi xuất F2 hoặc Dựng thử")
    row(right, w.caf_enabled, w.caf_engine).setStretch(1, 1)
    panel = QWidget()
    line = QHBoxLayout(panel)
    line.setContentsMargins(0, 0, 0, 0)

    def percent(title, maximum, tip):
        spin = QDoubleSpinBox()
        spin.setRange(0, maximum)
        spin.setDecimals(1)
        spin.setSingleStep(0.1)
        spin.setSuffix(" %")
        spin.setToolTip(tip)
        spin.setAccessibleName(title)
        line.addWidget(QLabel(title))
        line.addWidget(spin, 1)
        return spin

    w.caf_overlap = percent("Overlap", 10, "Lấn theo cạnh ngắn đầu ra để lấy mẫu")
    w.caf_feather = percent(
        "Feather", 5, "0% giữ nguyên pixel bên ngoài vùng thiếu trước khi nén JPEG"
    )
    load = button("Tải LaMa", call=lambda: install(w))
    line.addWidget(load)
    right.addWidget(panel)

    def sync(*_):
        w.caf_feather.setMaximum(min(5, w.caf_overlap.value()))
        w.caf_options = dict(
            engine=w.caf_engine.currentData(),
            overlap=w.caf_overlap.value(),
            feather=w.caf_feather.value(),
        )
        load.setVisible(w.caf_options["engine"] == "lama")
        panel.setVisible(w.caf_enabled.isChecked())
        w.caf_engine.setEnabled(w.caf_enabled.isChecked())

    for signal in (
        w.caf_engine.currentIndexChanged,
        w.caf_overlap.valueChanged,
        w.caf_feather.valueChanged,
        w.caf_enabled.toggled,
    ):
        signal.connect(sync)
    restore(w, None)
    sync()
    for signal in (w.caf_engine.currentIndexChanged, w.caf_overlap.valueChanged,
                   w.caf_feather.valueChanged):
        signal.connect(lambda *_: w._on_tune_preview_changed())
