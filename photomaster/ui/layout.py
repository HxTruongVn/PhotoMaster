from importlib.util import find_spec
import os
from pathlib import Path
from photomaster.icon_catalog import ROOT as ICONS, asset
from .icons import icon

from PySide6.QtCore import QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

def button(text, key="", call=None, tip=""):
    b = QPushButton(text)
    if key:
        b.setIcon(icon(key))
        b.setIconSize(QSize(18, 18))
        if not text and b.icon().isNull():
            b.setText({"close":"×","undo":"↶","redo":"↷","settings":"⚙","plus":"+","minus":"−",
                       "fit":"↔","reset":"↺"}.get(key,tip))
    b.setProperty("asset", key)
    b.setToolTip(tip or text)
    b.setAccessibleName(tip or text)
    if call:
        b.clicked.connect(lambda checked=False: call())
    return b


def row(layout, *items):
    line = QHBoxLayout()
    line.setSpacing(8)
    for item in items:
        if item is None:
            line.addStretch()
        else:
            line.addWidget(item)
    layout.addLayout(line)
    return line


class Number(QSpinBox):
    def display_value(self, n, dynamic=False):
        from PySide6.QtCore import QSignalBlocker

        with QSignalBlocker(self):
            # Keep the real minimum (e.g. 0% shoulder balance) editable in batch mode.
            if not hasattr(self, "_lower"):
                self._lower = self.minimum()
            self.setMinimum(self._lower - int(dynamic))
            self.setSpecialValueText("Auto" if dynamic else "")
            self.setValue(self.minimum() if dynamic else n)

    def setText(self, text):
        self.setValue(int(text))


class Adjustment(QSlider):
    def __init__(self, reset):
        super().__init__(Qt.Horizontal)
        self.reset = reset
        self.setToolTip("Nhấp đúp để khôi phục giá trị mặc định")

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.reset()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        # Scroll the panel without changing an adjustment under the pointer.
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


def section(w, parent, key, title, reset=None, expanded=True):
    head = QHBoxLayout()
    head.setSpacing(4)
    toggle = button(title)
    toggle.setObjectName("section")
    toggle.setCheckable(True)
    toggle.setChecked(expanded)
    w.sections[key] = toggle
    head.addWidget(toggle, 1)
    panel = QWidget()
    inner = QVBoxLayout(panel)
    inner.setContentsMargins(4, 3, 4, 7)
    inner.setSpacing(6)
    if reset:
        clear = button("", "reset", reset, "Đặt lại " + title.lower())
        head.addWidget(clear)
        toggle.toggled.connect(clear.setVisible)
        clear.setVisible(expanded)

    def show(opened):
        panel.setVisible(opened)
        toggle.setText(("▾   " if opened else "▸   ") + title)

    toggle.toggled.connect(show)
    show(expanded)
    parent.addLayout(head)
    parent.addWidget(panel)
    return inner


def adjustment_grid(parent):
    grid = QGridLayout()
    grid.setHorizontalSpacing(9)
    grid.setVerticalSpacing(4)
    grid.setColumnMinimumWidth(0, 110)
    grid.setColumnStretch(1, 1)
    parent.addLayout(grid)
    return grid


class Canvas(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.zoom = 1.0
        self.current = self.original = None
        self.compare = False
        self.anchor = None
        self.rect_img = QRect()
        self.setMinimumSize(225, 200)
        self.setToolTip("Kéo để căn ảnh • Lăn chuột để đổi tỉ lệ mặt")

    def adjust(self, n):
        self.zoom = min(4, max(0.5, self.zoom + n)) if n else 1.0
        self.owner.percent.setText(f"{self.zoom:.0%}")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            pix = self.original if self.compare else self.current
            if not pix:
                p.setPen(self.palette().windowText().color())
                p.drawText(
                    self.rect(),
                    Qt.AlignCenter,
                    "Mở ảnh để xem trước"
                    if self.owner.local
                    else "Bấm vào đây để lấy ảnh từ Photoshop",
                )
                return
            size = pix.size().scaled(self.size(), Qt.KeepAspectRatio) * self.zoom
            r = QRect(0, 0, size.width(), size.height())
            r.moveCenter(self.rect().center())
            self.rect_img = r
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(r, pix)
            if not self.compare and self.owner.session.landmarks:
                p.setPen(QPen(QColor(255, 255, 255, 190), 1, Qt.DashLine))
                y = r.top() + round(
                    r.height() * self.owner._compute_final_crop_params()["final_eye_y_pc"]
                )
                p.drawLine(r.left(), y, r.right(), y)
                p.drawLine(r.center().x(), r.top(), r.center().x(), r.bottom())
                p.setPen(QPen(Qt.white, 2))
                for x, dx in [(r.left() + 6, 15), (r.right() - 6, -15)]:
                    for y, dy in [(r.top() + 6, 15), (r.bottom() - 6, -15)]:
                        p.drawLine(x, y, x + dx, y)
                        p.drawLine(x, y, x, y + dy)
        finally:
            p.end()

    def mousePressEvent(self, e):
        if (
            e.button() == Qt.LeftButton
            and self.current
            and not self.compare
            and self.rect_img.contains(e.position().toPoint())
        ):
            self.owner.record()
            self.anchor = (
                e.position(),
                self.owner.sld_move_x.value(),
                round(100 * (1 - self.owner._compute_final_crop_params()["final_eye_y_pc"])),
            )
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.anchor:
            start, x, y = self.anchor
            diff = e.position() - start
            self.owner.sld_move_x.setValue(round(x + 100 * diff.x() / self.rect_img.width()))
            if abs(diff.y()) >= 1:
                self.owner.hair_fit.setChecked(False)
                self.owner.sld_y.setValue(round(y - 100 * diff.y() / self.rect_img.height()))

    def mouseReleaseEvent(self, e):
        self.anchor = None
        self.unsetCursor()
        self.owner.record()

    def wheelEvent(self, e):
        if self.current and e.angleDelta().y():
            self.owner.sld_dist.setValue(
                self.owner.sld_dist.value() + (1 if e.angleDelta().y() > 0 else -1)
            )
            self.owner.record()
            e.accept()


def build(w, local, specs, themes, group):
    w.local = local
    w.setWindowIcon(icon("app"))
    w.is_mini = False

    w.restoring = False
    w.history_timer = QTimer(w)
    w.history_timer.setSingleShot(True)
    w.history_timer.timeout.connect(w.record)
    root = QVBoxLayout(w)
    root.setContentsMargins(1, 1, 1, 1)
    root.setSpacing(0)
    w.title_bar = QFrame()
    w.title_bar.setObjectName("titleBar")
    title = QHBoxLayout(w.title_bar)
    w.title_bar.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    title.setContentsMargins(9, 2, 6, 2)
    w.btn_main_toggle = button("Photo Master", "app", w.toggle_mini_ui, "Chuyển Mini / Standard")
    w.btn_main_toggle.setObjectName("brand")
    w.connection = QLabel("●  Độc lập" if local else "●  Đang chờ Photoshop")
    w.update_connection_color(local)
    w.btn_mini_run = button("Xuất ảnh  F2", "export", w.run_process)
    w.btn_mini_run.setObjectName("runButton")
    w.btn_mini_run.setFixedSize(146, 28)
    w.btn_mini_run.setStyleSheet("QPushButton#runButton {font-size:14px; padding:3px 8px;}")
    w.btn_mini_run.hide()
    title.addWidget(w.btn_main_toggle)
    title.addWidget(w.connection)

    title.addWidget(w.btn_mini_run)
    from .delivery import OutputDialog, download_model

    w.settings = QDialog(w)
    w.settings.setWindowTitle("Cài đặt")
    holder = QVBoxLayout(w.settings)
    scroller = QScrollArea()
    scroller.setWidgetResizable(True)
    content = QWidget()
    scroller.setWidget(content)
    holder.addWidget(scroller)
    w.settings.resize(570, min(700, w.screen().availableGeometry().height() - 85))
    options = QVBoxLayout(content)
    w.repair = QCheckBox("Vá lỗ nhỏ trong vùng người")
    w.repair.setChecked(True)
    w.repair.toggled.connect(w._on_tune_preview_changed)
    options.addWidget(w.repair)

    def edit_rules():
        from photomaster.core.portrait_rules import editable_file
        from PySide6.QtWidgets import QMessageBox

        try:
            path = editable_file()
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                QMessageBox.information(w.settings, "Mở bằng trình soạn thảo", str(path))
        except OSError as exc:
            QMessageBox.warning(w.settings, "Quy tắc chân dung", str(exc))

    options.addWidget(button("Mở quy tắc chân dung (JSON)…", call=edit_rules))
    w.theme_combo = QComboBox()
    w.theme_combo.addItems(list(themes))
    w.theme_combo.currentTextChanged.connect(w.change_theme)
    w.sld_alpha = QSlider(Qt.Horizontal)
    w.sld_alpha.setRange(20, 100)
    w.sld_alpha.setValue(100)
    w.sld_alpha.valueChanged.connect(w.update_alpha)
    w.chk_reopen = QCheckBox("Xem JPEG sau khi lưu" if local else "Mở lại bản lưu")
    w.chk_reopen.setChecked(True)
    row(options, QLabel("Giao diện"), w.theme_combo)
    row(options, QLabel("Độ hiển thị"), w.sld_alpha)
    options.addWidget(w.chk_reopen)
    if not local:
        w.ps_options = {}
        for key, label, default in [
            ("refine", "Tinh chỉnh viền và giảm ám phông trơn", True),
            ("sharp", "Làm nét nhẹ vùng mắt", False),
            ("srgb", "Chuyển sang sRGB trước khi xử lý", True),
            ("psd", "Lưu thêm PSD có lớp", False),
        ]:
            opt = QCheckBox(label)
            opt.setChecked(default)
            options.addWidget(opt)
            w.ps_options[key] = opt
        w.ps_options["srgb"].toggled.connect(w.ps_options["refine"].setEnabled)
        w.ps_options["refine"].setToolTip(
            "Áp dụng trong không gian sRGB. Tắt sRGB sẽ bỏ qua bước này."
        )
    if local:
        w.cut_engine = QComboBox()
        w.cut_engine.addItem("Chân dung · MediaPipe", 0)
        model = Path(os.getenv("U2NET_HOME") or Path.home() / ".u2net") / "isnet-general-use.onnx"
        if model.is_file() and find_spec("onnxruntime"):
            w.cut_engine.addItem("IS-Net · CPU", 1)
        w.cut_engine.addItem("MODNet · CPU", 2)
        w.cut_engine.addItem("Tự động · Phối hợp", 3)
        w.cut_engine.setToolTip(
            "Tự động dùng MODNet nếu đã tải và MediaPipe để bù phần áo bị hụt. Khi thiếu MODNet, chỉ chạy MediaPipe."
        )
        w.studio_edges = QCheckBox("Tinh chỉnh viền trên phông trơn")
        w.studio_edges.setChecked(True)
        options.addWidget(w.studio_edges)
        w.keep_mask = QCheckBox("Lưu thêm mặt nạ PNG vào thư mục Masks")
        options.addWidget(w.keep_mask)
    w.combo_backup = QComboBox()
    w.combo_backup.addItem("(Trống)")
    if not local:
        w.combo_backup.activated.connect(w.reopen_backup_file)
    if not local:
        row(options, QLabel("Làm lại ảnh gốc"), w.combo_backup)
    else:
        w.combo_backup.hide()
    w.start_mode = QComboBox()
    w.start_mode.addItems(["Theo cấu hình đã lưu", "Tiêu chuẩn", "Mini", "Phóng to"])
    row(options, QLabel("Cửa sổ khi mở"), w.start_mode)
    from .display import DEFAULT_INSET

    w.display_mode = QComboBox()
    w.display_mode.addItem("Cửa sổ thông thường", "normal")
    w.display_mode.addItem("Chỉ nổi trên Photoshop", "smart")
    w.display_mode.addItem("Luôn trên cùng", "always")
    w.display_mode.setCurrentIndex(0 if local else 1)
    w.mini_inset = QSpinBox()
    w.mini_inset.setRange(0, 2000)
    w.mini_inset.setSuffix(" px")
    w.mini_inset.setValue(DEFAULT_INSET)
    row(
        options,
        QLabel("Hiển thị"),
        w.display_mode,
        QLabel("Lùi Mini từ phải"),
        w.mini_inset,
    )
    w.auto_mini = QCheckBox("Tự thu về Mini khi trở lại Photoshop")
    w.auto_mini.setChecked(not local)
    options.addWidget(w.auto_mini)
    if not local:
        w.close_with_ps = QCheckBox("Đóng Photo Master khi thoát Photoshop")
        w.close_with_ps.setChecked(True)
        options.addWidget(w.close_with_ps)
    w.remember_settings = QCheckBox("Nhớ thiết lập lần dùng cuối")
    w.remember_settings.setToolTip(
        "Bỏ chọn để dùng mặc định riêng. Nếu chưa có, ứng dụng lấy thiết lập hiện tại."
    )
    options.addWidget(w.remember_settings)
    w.save_defaults = button(
        "Lưu làm mặc định", tip="Ghi lại thiết lập hiện tại và tắt chế độ nhớ lần cuối"
    )
    w.open_config = button("Thư mục JSON", "folder")
    row(options, w.save_defaults, w.open_config, button("Đóng", call=w.settings.accept))
    w.pin_button = button("Ghim", "pin")
    w.pin_button.setObjectName("pin")
    w.pin_button.setCheckable(True)
    w.settings_btn = button("", "settings", w.settings.exec, "Cài đặt")
    w.btn_close = button("", "close", w.on_closing, "Đóng")
    title.addWidget(w.btn_close)
    w.btn_close.hide()
    w.title_bar.installEventFilter(w)
    root.addWidget(w.title_bar)
    w.main_container = QScrollArea()
    w.main_container.setWidgetResizable(True)
    w.main_container.setFrameShape(QFrame.NoFrame)
    w.main_container.setMinimumSize(390, 300)
    content = QWidget()
    w.main_container.setWidget(content)
    root.addWidget(w.main_container, 1)
    main = QVBoxLayout(content)
    main.setContentsMargins(0, 0, 0, 0)
    main.setSpacing(0)
    w.btn_pick_preview = button("Mở ảnh", "folder", w._pick_preview_images)
    w.btn_grab_ps = button("Lấy từ PS", call=None if local else w.load_active_ps_preview)
    w.btn_grab_ps.setObjectName("blue")
    w.btn_grab_ps.setVisible(not local)
    w.filename = QLabel("Chưa chọn ảnh")
    w.filename.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.undo_btn = button("", "undo", lambda: w.step(-1), "Hoàn tác")
    w.redo_btn = button("", "redo", lambda: w.step(1), "Làm lại")
    icons = button(
        "Thư mục Icon",
        "folder",
        lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(ICONS))),
    )
    options.insertWidget(options.count() - 1, icons)
    w.external_button = button("Ứng dụng ngoài", "external", call=lambda: w.external_apps.exec())
    w.more = button("⋯", tip="Phiên chỉnh sửa và thông tin ảnh")
    w.more.setObjectName("more")
    w.bar_controls = [w.btn_pick_preview, w.filename, w.more, w.pin_button, w.settings_btn]
    if not local:
        w.bar_controls.insert(1, w.btn_grab_ps)
    for item in w.bar_controls:
        title.insertWidget(title.count() - 1, item, int(item is w.filename))
    w.connection.setMaximumWidth(195)
    w.connection.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
    w.connection.setMinimumWidth(0)
    body = QSplitter(Qt.Horizontal)
    w.body_box = body
    w.panel_width = 456
    body.setChildrenCollapsible(False)
    body.setHandleWidth(6)
    main.addWidget(body, 1)
    w.left = QFrame()
    w.left.setObjectName("canvas")
    body.addWidget(w.left)
    left = QVBoxLayout(w.left)
    left.setContentsMargins(12, 14, 12, 12)
    if not local:
        w.preview_kind = QLabel("")
        w.preview_kind.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        w.preview_kind.setAlignment(Qt.AlignCenter)
        w.preview_kind.setStyleSheet("font-size:13px;font-weight:600;padding:2px")
        left.addWidget(w.preview_kind)
    w.canvas = Canvas(w)
    left.addWidget(w.canvas, 1)
    w.ps_render = button("Dựng thử", "proof", call=w._render_proof if local else w._ps_preview)
    w.compare_btn = button("So sánh", "compare", tip="Giữ để xem ảnh gốc")
    w.compare_btn.pressed.connect(lambda: w.compare(True))
    w.compare_btn.released.connect(lambda: w.compare(False))
    w.percent = QLabel("100%")
    w.zoom_out = button("", "minus", lambda: w.canvas.adjust(-0.25), "Thu nhỏ ảnh")
    w.zoom_in = button("", "plus", lambda: w.canvas.adjust(0.25), "Phóng ảnh")
    w.fit = button("", "fit", lambda: w.canvas.adjust(0), "Vừa khung")
    items = [w.undo_btn, w.redo_btn, w.compare_btn, w.zoom_out, w.percent, w.zoom_in, w.fit]
    items.append(w.ps_render)
    for item in items:
        if isinstance(item, QPushButton):
            item.setObjectName("viewControl")
    w.view_bar = row(left, None, *items, None)
    scroll = QScrollArea()
    w.right_scroll = scroll
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    w.right = QWidget()
    scroll.setWidget(w.right)
    body.addWidget(scroll)
    body.setStretchFactor(0, 1)
    body.setStretchFactor(1, 0)

    def remember_width(*_):
        if body.orientation() == Qt.Horizontal and not w.is_mini:
            w.panel_width = body.sizes()[1]

    body.splitterMoved.connect(remember_width)
    stack = QVBoxLayout(w.right)
    stack.setContentsMargins(9, 5, 9, 8)
    stack.setSpacing(5)
    w.sections = {}
    right = section(w, stack, "spec", "Quy cách ảnh")
    frame = section(w, stack, "frame", "Căn chỉnh", w._reset_tune_sliders)
    background = section(w, stack, "background", "Nền và mở rộng")
    color = section(w, stack, "color", "Màu sắc và ánh sáng", w.reset_color)
    regions = section(w, stack, "regions", "Chỉnh sửa vùng", expanded=False)
    w.auto_btn = button("Tinh chỉnh và trang phục…", "clothes", call=w.automatic_tools)
    w.region_btn = button("Chỉnh vùng", "lasso", call=w._edit_regions)
    regions.addWidget(w.auto_btn)
    regions.addWidget(w.region_btn)
    if not local:
        w.import_mask_btn = button("Tạo lớp từ vùng chọn PS", "mask", call=w._import_ps_mask)
        regions.addWidget(w.import_mask_btn)
    w.combo = QComboBox()
    w.combo.setEditable(True)
    w.combo.setInsertPolicy(QComboBox.NoInsert)
    w.combo.addItems(list(specs))
    w.combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    dpi = QComboBox()
    dpi.setEditable(True)
    dpi.setMinimumWidth(max(96, dpi.fontMetrics().horizontalAdvance("00000") + 52))
    dpi.addItems(["300", "600", "150", "200", "240"])
    w.dpi_input = dpi.lineEdit()
    w.dpi_input.editingFinished.connect(w._on_tune_preview_changed)
    row(right, QLabel("Loại ảnh"), w.combo, dpi, QLabel("DPI")).setStretch(1, 1)
    from .external_apps import ExternalApps

    w.external_apps = ExternalApps(w)
    w.output_dialog = OutputDialog(w)
    w.physical = QCheckBox("In đúng mm")
    w.hair_fit = QCheckBox("Căn đỉnh tóc")
    w.hair_fit.setToolTip(
        "Chừa khoảng 10% phía trên tóc nếu nhận diện được. Tắt để chỉnh độ cao bằng tay."
    )
    row(right, w.physical, None, button("Ảnh số…", call=w.output_dialog.exec, tip="Thiết lập kích thước và dung lượng ảnh số"))
    for control in (w.physical, w.hair_fit):
        control.toggled.connect(w._on_tune_preview_changed)
    right = background
    w.chk_cut = QCheckBox("Tách nền")
    w.chk_cut.setChecked(True)
    from .caf import attach

    w.caf_enabled = QCheckBox("Tự bù mép CAF")
    w.caf_enabled.setToolTip(
        "Tự bù khi khung vượt ảnh. Màu cam đánh dấu vùng thiếu. Nhấn Ctrl+P để dựng thử."
    )
    w.caf_enabled.toggled.connect(w._on_tune_preview_changed)
    w.frame_bg_row = group(["Trắng", "Xanh", "Tùy chỉnh"])
    w.bg_mode = w.frame_bg_row
    row(right, w.chk_cut, None, w.bg_mode)
    w.edit_mask_btn = button("Sửa mask nền", "brush", call=w._edit_mask)
    if local:
        right.addWidget(w.edit_mask_btn)
    else:
        w.exchange_btn = button("Sửa mask trong PS…", "mask", call=w._edit_in_ps,
                                tip="Chỉnh trên bản sao trong Photoshop và nhận lại mask")
        row(right, w.edit_mask_btn, w.exchange_btn)
    w.chk_cut.toggled.connect(w.edit_mask_btn.setEnabled)
    if local:
        row(
            right,
            QLabel("Mô hình"),
            w.cut_engine,
            button("Tải MODNet…", "install", call=lambda: download_model(w)),
        ).setStretch(1, 1)
        w.chk_cut.toggled.connect(w.cut_engine.setEnabled)
    w.frame_hex = QFrame()
    field = QHBoxLayout(w.frame_hex)
    field.setContentsMargins(0, 0, 0, 0)
    field.addWidget(QLabel("Màu nền #"))
    w.hex_input = QLineEdit("2772D0")
    field.addWidget(w.hex_input)
    right.addWidget(w.frame_hex)
    w.frame_hex.hide()
    w.bg_mode.currentTextChanged.connect(w.toggle_bg_mode)
    w.chk_cut.toggled.connect(w.bg_mode.setEnabled)
    w.chk_cut.toggled.connect(w.frame_hex.setEnabled)
    attach(w, right)
    w.chk_auto_level = QCheckBox("Tự cân góc xoay")
    w.chk_auto_level.setChecked(True)
    row(frame, w.hair_fit, None, w.chk_auto_level)
    framing = adjustment_grid(frame)
    colors = adjustment_grid(color)
    w.modes = {}
    w.portrait_sliders = {}
    w.portrait_values = {}
    from photomaster.core.portrait_tools import LIMITS

    w.portrait_hint = QLabel()
    w.portrait_hint.setWordWrap(True)
    color.addWidget(w.portrait_hint)
    for i, (key, name) in enumerate(
        [
            ("balance", "Cân vai"),
            ("light", "Sáng da"),
            ("saturation", "Màu da"),
            ("hair", "Sáng tóc"),
        ]
    ):
        ctrl = QCheckBox(name)
        ctrl.setProperty("base", name)
        ctrl.clicked.connect(lambda checked, k=key: w.toggle_auto(k, checked))
        w.modes[key] = ctrl
        slider = Adjustment(lambda k=key: w.tune_portrait(k, 0))
        slider.setRange(*LIMITS[key])
        slider.setAccessibleName(name)
        slider.setTracking(False)
        value = Number()
        value.setRange(*LIMITS[key])
        value.setSuffix("%")
        value.setKeyboardTracking(False)
        value.setAccessibleName(name)
        value.setFixedWidth(78)
        value.valueChanged.connect(lambda n, k=key: w.tune_portrait(k, n))
        slider.sliderMoved.connect(lambda n, field=value: field.display_value(n))
        slider.valueChanged.connect(lambda n, k=key: w.tune_portrait(k, n))
        slider.sliderReleased.connect(w.refresh_edits, Qt.QueuedConnection)
        w.portrait_sliders[key] = slider
        w.portrait_values[key] = value
        grid, pos = (framing, 4) if key == "balance" else (colors, i + 1)
        grid.addWidget(ctrl, pos, 0)
        grid.addWidget(slider, pos, 1)
        grid.addWidget(value, pos, 2)
    w.sliders = []
    for i, (attr, name, lo, hi, val, unit, lbl) in enumerate(
        [
            ("dist", "Tỉ lệ mặt", 10, 60, 20, "%", "dist"),
            ("y", "Độ cao mặt", 20, 90, 67, "%", "y"),
            ("move_x", "Dịch ngang", -25, 25, 0, "%", "move_x"),
            ("rot_tune", "Xoay", -15, 15, 0, "°", "rot"),
            ("bright_tune", "Độ sáng", -50, 50, 0, "", "bright"),
            ("contrast_tune", "Tương phản", -50, 50, 0, "", "contrast"),
        ]
    ):
        grid = framing if i < 4 else colors
        slider = Adjustment(lambda k=attr: w.reset_adjustment(k))
        spin = Number()
        spin.setKeyboardTracking(False)
        spin.setSuffix(unit)
        spin.setFixedWidth(78)
        for ctrl in (slider, spin):
            ctrl.setRange(lo, hi)
            ctrl.setValue(val)
            ctrl.setAccessibleName(name)
        setattr(w, "sld_" + attr, slider)
        setattr(w, "lbl_" + lbl + "_val", spin)
        w.sliders.append(slider)
        slider.valueChanged.connect(spin.setValue)
        if attr == "y":

            def set_height(n):
                if n != w.sld_y.value() and not w.restoring:
                    w.hair_fit.setChecked(False)
                w.sld_y.setValue(n)

            spin.valueChanged.connect(set_height)
        else:
            spin.valueChanged.connect(slider.setValue)
        if i == 3:
            slider.valueChanged.connect(w._on_manual_rot_changed)
        slider.valueChanged.connect(w._on_tune_preview_changed)
        slider.valueChanged.connect(w.queue_history)
        slider.sliderReleased.connect(w.record)
        i = i if i < 4 else i - 4
        grid.addWidget(QLabel(name), i, 0)
        grid.addWidget(slider, i, 1)
        grid.addWidget(spin, i, 2)
    for toggle in (w.hair_fit, w.physical, w.repair):
        toggle.toggled.connect(w.queue_history)
    w.sld_y.sliderPressed.connect(lambda: w.hair_fit.setChecked(False))

    w.chk_auto_level.toggled.connect(w._on_auto_level_toggled)
    w.chk_auto_level.toggled.connect(w.queue_history)
    w.combo.currentTextChanged.connect(w.sync_preset)
    for signal in (
        w.dpi_input.textChanged,
        w.bg_mode.currentTextChanged,
        w.chk_cut.toggled,
        w.hex_input.textChanged,
    ):
        signal.connect(w.queue_history)
    w.lbl_checklist = QLabel("Chờ ảnh để kiểm tra khung")
    w.lbl_checklist.setWordWrap(True)
    stack.addStretch(1)
    left.insertWidget(0, w.lbl_checklist)
    w.lbl_checklist.hide()
    w.btn = button("Xuất ảnh   F2", "export", w.run_process)
    w.btn.setObjectName("runButton")
    w.btn.setMinimumHeight(42)
    w.drive_combo = QLineEdit(w.save_dir)
    w.drive_combo.setReadOnly(True)
    w.drive_combo.setPlaceholderText("Chọn thư mục trước khi xuất ảnh")
    w.batch_controls = QFrame()
    controls = QHBoxLayout(w.batch_controls)
    controls.setContentsMargins(15, 3, 15, 0)
    w.auto_regions = QCheckBox("Tự phân vùng")
    w.auto_regions.setChecked(True)
    w.auto_regions.setToolTip(
        "Lần đầu tải khoảng 16 MB. Chỉ kiểm tra các vùng cần cho hiệu ứng đã bật."
    )
    w.save_regions = QCheckBox("Lưu mask PNG")
    w.recipe_label = QLabel("Chưa chọn hiệu ứng")
    options.insertWidget(options.count() - 1, w.save_regions)
    w.strict_regions = QCheckBox("Lọc nghiêm ngặt")
    w.strict_regions.setToolTip(
        "Chuyển ảnh có bất kỳ cảnh báo phân vùng nào sang danh sách kiểm tra"
    )
    w.auto_regions.toggled.connect(w.strict_regions.setEnabled)
    for ctrl in (w.auto_regions, w.strict_regions, w.recipe_label):
        controls.addWidget(ctrl)
    w.auto_regions.toggled.connect(w.save_regions.setEnabled)
    w.auto_regions.toggled.connect(w.recipe_label.setEnabled)
    controls.addStretch()
    w.recipe_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    main.addWidget(w.batch_controls)
    w.batch_controls.hide()
    w.review_btn = button("Kiểm tra", call=w.show_review)
    w.review_btn.hide()
    w.chk_batch = QCheckBox("Hàng loạt")
    w.chk_batch.toggled.connect(w.batch_controls.setVisible)
    w.btn_select_batch_dir = button("Nguồn…", "folder", call=w.select_batch_src_dir)
    w.btn_select_batch_dir.hide()
    w.chk_batch.toggled.connect(lambda checked: w.toggle_batch_mode())
    w.chk_batch.toggled.connect(w.btn_select_batch_dir.setVisible)
    w.destination = button("Lưu vào", "folder", w.choose_dest)
    controls.addWidget(w.btn_select_batch_dir)
    footer = QHBoxLayout()
    main.addLayout(footer)
    row(footer, w.destination, w.drive_combo).setStretch(1, 1)
    row(footer, w.chk_batch, w.review_btn, w.external_button, w.btn)
    footer.setStretch(0, 1)
    footer.setContentsMargins(15, 9, 15, 4)
    w.status = QLabel()
    w.status.setContentsMargins(15, 2, 15, 5)
    w.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    w.footer = footer
    w.status_bar = QStatusBar()
    w.status_bar.setSizeGripEnabled(False)
    w.status_bar.addWidget(w.status, 1)
    main.addWidget(w.status_bar)
    from .actions import install

    install(w)
    w.locked_controls = [
        w.batch_controls,
        w.review_btn,
        w.chk_batch,
        w.btn_select_batch_dir,
        w.destination,
        w.external_button,
        w.more,
        w.undo_btn,
        w.redo_btn,
    ]
    w.apply_style()
    w.record()
    w.resize(940, 680)


def style(theme):
    return (
        """
QWidget {font-family:'Segoe UI','DejaVu Sans'; font-size:14px; color:@text; background:@bg;}
QFrame#titleBar {background:@bar;}
QStatusBar::item {border:none;}
QPushButton#viewControl {padding:5px 6px;}
QPushButton#more {font-size:18px;font-weight:bold;padding:3px 10px;}
QPushButton#more::menu-indicator {image:none;}
QFrame#canvas {background:@canvas;}
QSplitter::handle {background:@border;}
QSplitter::handle:hover {background:#1674d6;}
QPushButton#section {text-align:left;font-weight:bold;background:@bar;border:1px solid @bar;}
QPushButton#section:hover {border-color:#1674d6;}
QDoubleSpinBox {background:@input;border:1px solid @border;border-radius:5px;padding:4px;}
QLabel,QCheckBox,QSlider {background:transparent;}
QPushButton,QLineEdit,QSpinBox,QComboBox {border:1px solid @border;border-radius:5px;padding:5px 9px;background:@input;min-height:19px;}
QPushButton:hover {border-color:#1674d6;background:@bar;}
QPushButton:disabled {color:#8597ac;}
QPushButton#pin:checked,QPushButton#blue,QPushButton#segBtn:checked {background:#076acb;color:white;border-color:#0560b6;}
QPushButton#brand {font-size:17px;font-weight:bold;border:none;background:transparent;}
QPushButton#runButton {background:#d75500;color:white;font-weight:bold;font-size:16px;padding:5px 18px;border:none;}
QPushButton#runButton:hover {background:#e56406;}
QSlider {min-height:23px;}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#b7c3d3;}
QSlider::sub-page:horizontal {background:#076bc8;border-radius:2px;}
QSlider::handle:horizontal {width:16px;background:#066ccf;margin:-6px 0;border-radius:8px;}
QCheckBox::indicator {background:@input;border:1px solid #98abc0;width:17px;height:17px;border-radius:4px;}
QCheckBox::indicator:checked {background:#006bca;image:url("@tick");}
QDoubleSpinBox::up-button,QDoubleSpinBox::down-button,QSpinBox::up-button,QSpinBox::down-button {width:18px;height:13px;border:none;}
QDoubleSpinBox::up-arrow,QSpinBox::up-arrow {image:url("@up");width:11px;height:10px;}
QDoubleSpinBox::down-arrow,QSpinBox::down-arrow {image:url("@down");width:11px;height:10px;}
QComboBox::drop-down {border:none;width:21px;}
QComboBox::down-arrow {image:url("@down");width:14px;height:14px;}
""".replace("@text", theme["text"])
        .replace("@bg", theme["bg"])
        .replace("@input", theme["input_bg"])
        .replace("@border", theme["border"])
        .replace("@bar", theme["titlebar"])
        .replace(
            "@canvas",
            "#e1e9f3" if theme["input_bg"] == "#ffffff" else theme["titlebar_hover"],
        )
        .replace("@tick", (asset("check") or ICONS / "check.svg").as_posix())
        .replace("@up", (asset("up") or ICONS / "up.svg").as_posix())
        .replace("@down", (asset("down") or ICONS / "down.svg").as_posix())
    )
