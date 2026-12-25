from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QPainter,
    QPen,
    QShortcut,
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
    QVBoxLayout,
    QWidget,
)

ICONS = Path(__file__).resolve().parents[2] / "Icon"


def icon(key):
    return QIcon(str(ICONS / (key + ".svg")))


def button(text, key="", call=None, tip=""):
    b = QPushButton(text)
    if key:
        b.setIcon(icon(key))
        b.setIconSize(QSize(18, 18))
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
    def setText(self, text):
        self.setValue(int(text))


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
                p.setPen(QColor("#415e79"))
                p.drawText(
                    self.rect(),
                    Qt.AlignCenter,
                    "Mở ảnh để xem trước" if self.owner.local else "Mở ảnh hoặc lấy từ Photoshop",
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
                y = r.top() + round(r.height() * (1 - self.owner.sld_y.value() / 100))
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
            self.anchor = (e.position(), self.owner.sld_move_x.value(), self.owner.sld_y.value())
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.anchor:
            start, x, y = self.anchor
            diff = e.position() - start
            self.owner.sld_move_x.setValue(round(x + 100 * diff.x() / self.rect_img.width()))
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
    w.is_adv_show = True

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
    title.setContentsMargins(9, 2, 6, 2)
    w.btn_main_toggle = button("Photo Master", "app", w.toggle_mini_ui, "Chuyển Mini / Standard")
    w.btn_main_toggle.setObjectName("brand")
    w.connection = QLabel("●  Độc lập" if local else "●  Đang chờ Photoshop")
    w.connection.setStyleSheet("color:#168552" if local else "color:#98510a")
    w.btn_mini_run = button("Xuất ảnh  F2", "export", w.run_process)
    w.btn_mini_run.setObjectName("runButton")
    w.btn_mini_run.hide()
    title.addWidget(w.btn_main_toggle)
    title.addWidget(w.connection)
    title.addStretch()
    title.addWidget(w.btn_mini_run)
    w.settings = QDialog(w)
    w.settings.setWindowTitle("Cài đặt")
    options = QVBoxLayout(w.settings)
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
            ("caf", "Lấp mép thiếu khi giữ nền gốc (Content-Aware)", False),
            ("srgb", "Chuyển sang sRGB trước khi xử lý", True),
            ("psd", "Lưu thêm PSD có lớp", False),
        ]:
            opt = QCheckBox(label)
            opt.setChecked(default)
            options.addWidget(opt)
            w.ps_options[key] = opt
        w.ps_options["caf"].setEnabled(False)
        w.ps_options["srgb"].toggled.connect(w.ps_options["refine"].setEnabled)
        w.ps_options["refine"].setToolTip("Áp dụng trong không gian sRGB. Tắt sRGB sẽ bỏ qua bước này.")
    if local:
        w.cut_engine = QComboBox()
        w.cut_engine.addItems(["Chân dung · MediaPipe", "IS-Net · rembg (tùy chọn)"])
        row(options, QLabel("Tách nền"), w.cut_engine)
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
    w.output_setting = QLineEdit()
    w.output_setting.setReadOnly(True)
    w.output_setting.setPlaceholderText("Hỏi khi xuất lần đầu")
    row(options, button("Lưu vào", "folder", w.choose_dest), w.output_setting)
    w.start_mode = QComboBox()
    w.start_mode.addItems(["Theo cấu hình đã lưu", "Tiêu chuẩn", "Mini", "Phóng to"])
    row(options, QLabel("Cửa sổ khi mở"), w.start_mode)
    w.remember_settings = QCheckBox("Nhớ thiết lập lần dùng cuối")
    w.remember_settings.setToolTip("Bỏ chọn để dùng mặc định riêng. Nếu chưa có, ứng dụng lấy thiết lập hiện tại.")
    options.addWidget(w.remember_settings)
    w.save_defaults = button("Lưu làm mặc định", tip="Ghi lại thiết lập hiện tại và tắt chế độ nhớ lần cuối")
    w.open_config = button("Thư mục JSON")
    row(options, w.save_defaults, w.open_config, button("Đóng", call=w.settings.accept))
    w.bar_controls = [
        button("", "settings", w.settings.exec, "Cài đặt"),
        button("", "minus", w.showMinimized, "Thu nhỏ"),
        button(
            "", "maximize", lambda: w.showNormal() if w.isMaximized() else w.showMaximized(), "Phóng to"
        ),
    ]
    for b in w.bar_controls:
        title.addWidget(b)
    w.btn_close = button("", "close", w.on_closing, "Đóng")
    title.addWidget(w.btn_close)
    w.title_bar.installEventFilter(w)
    root.addWidget(w.title_bar)
    w.main_container = QWidget()
    root.addWidget(w.main_container, 1)
    main = QVBoxLayout(w.main_container)
    main.setContentsMargins(0, 0, 0, 0)
    main.setSpacing(0)
    w.btn_pick_preview = button("Mở ảnh", "folder", w._pick_preview_images)
    w.btn_grab_ps = button("Ps   Lấy từ PS", call=None if local else w.load_active_ps_preview)
    w.btn_grab_ps.setObjectName("blue")
    w.btn_grab_ps.setVisible(not local)
    w.filename = QLabel("Chưa chọn ảnh")
    w.filename.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    w.undo_btn = button("", "undo", lambda: w.step(-1), "Hoàn tác căn chỉnh")
    w.redo_btn = button("", "redo", lambda: w.step(1), "Làm lại căn chỉnh")
    icons = button(
        "Thư mục Icon", "folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(ICONS)))
    )
    bar = row(main, w.btn_pick_preview, w.btn_grab_ps, w.filename, icons, w.undo_btn, w.redo_btn)
    bar.setStretch(2, 1)
    bar.setContentsMargins(16, 9, 16, 9)
    body = QHBoxLayout()
    body.setSpacing(0)
    main.addLayout(body, 1)
    w.left = QFrame()
    w.left.setObjectName("canvas")
    body.addWidget(w.left, 1)
    left = QVBoxLayout(w.left)
    left.setContentsMargins(12, 14, 12, 12)
    if not local:
        w.preview_kind = QLabel("")
        w.preview_kind.setAlignment(Qt.AlignCenter)
        w.preview_kind.setStyleSheet("font-size:13px;font-weight:600;padding:2px")
        left.addWidget(w.preview_kind)
    w.canvas = Canvas(w)
    left.addWidget(w.canvas, 1)
    w.edit_mask_btn = button(
        "Sửa vùng chọn", call=w._edit_mask, tip="Dùng cọ giữ lại hoặc xóa vùng nền"
    )
    w.edit_mask_btn.setObjectName("blue")
    if not local:
        w.ps_render = button("Xem trước bằng Photoshop", call=w._ps_preview)
        w.ps_render.setObjectName("blue")
        row(left, w.ps_render, w.edit_mask_btn)
    else:
        left.addWidget(w.edit_mask_btn)
    compare = button("So sánh", "compare", tip="Giữ để xem ảnh gốc")
    compare.pressed.connect(lambda: w.compare(True))
    compare.released.connect(lambda: w.compare(False))
    w.percent = QLabel("100%")
    row(
        left,
        None,
        compare,
        button("", "minus", lambda: w.canvas.adjust(-0.25), "Thu nhỏ ảnh"),
        w.percent,
        button("", "plus", lambda: w.canvas.adjust(0.25), "Phóng ảnh"),
        button("", "fit", lambda: w.canvas.adjust(0), "Vừa khung"),
        None,
    )
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    w.right = QWidget()
    scroll.setWidget(w.right)
    scroll.setMinimumWidth(426)
    body.addWidget(scroll, 1)
    right = QVBoxLayout(w.right)
    right.setContentsMargins(16, 14, 16, 12)
    right.setSpacing(10)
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
    w.chk_cut = QCheckBox("Tách nền")
    w.chk_cut.setChecked(True)
    if not local:
        w.chk_cut.toggled.connect(lambda cut: w.ps_options["caf"].setEnabled(not cut))
    w.frame_bg_row = group(["Trắng", "Xanh", "Tùy chỉnh"])
    w.bg_mode = w.frame_bg_row
    row(right, w.chk_cut, None, w.bg_mode)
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
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background:#b6c4d4")
    right.addWidget(line, 0)
    heading = QLabel("Căn chỉnh")
    heading.setStyleSheet("font-size:19px;font-weight:bold")
    row(right, heading, None, button("Đặt lại", "reset", w._reset_tune_sliders))
    w.chk_auto_level = QCheckBox("Tự cân bằng góc xoay")
    w.chk_auto_level.setChecked(True)
    right.addWidget(w.chk_auto_level)
    grid = QGridLayout()
    grid.setSpacing(10)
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
        slider = QSlider(Qt.Horizontal)
        spin = Number()
        spin.setSuffix(unit)
        spin.setFixedWidth(76)
        for ctrl in (slider, spin):
            ctrl.setRange(lo, hi)
            ctrl.setValue(val)
            ctrl.setAccessibleName(name)
        setattr(w, "sld_" + attr, slider)
        setattr(w, "lbl_" + lbl + "_val", spin)
        w.sliders.append(slider)
        slider.valueChanged.connect(spin.setValue)
        spin.valueChanged.connect(slider.setValue)
        if i == 3:
            slider.valueChanged.connect(w._on_manual_rot_changed)
        slider.valueChanged.connect(w._on_tune_preview_changed)
        slider.valueChanged.connect(w.queue_history)
        slider.sliderReleased.connect(w.record)
        grid.addWidget(QLabel(name), i, 0)
        grid.addWidget(slider, i, 1)
        grid.addWidget(spin, i, 2)
    grid.setColumnStretch(1, 1)
    right.addLayout(grid, 5)
    w.chk_auto_level.toggled.connect(w._on_auto_level_toggled)
    w.chk_auto_level.toggled.connect(w.queue_history)
    w.combo.currentTextChanged.connect(w.sync_preset)
    w.lbl_checklist = QLabel("Chờ ảnh để kiểm tra khung")
    w.lbl_checklist.setWordWrap(True)
    right.addWidget(w.lbl_checklist)
    w.btn = button("Xuất ảnh   F2", "export", w.run_process)
    w.btn.setObjectName("runButton")
    w.btn.setMinimumHeight(42)
    w.drive_combo = QLineEdit(w.save_dir)
    w.drive_combo.textChanged.connect(w.output_setting.setText)
    w.drive_combo.setReadOnly(True)
    w.drive_combo.setPlaceholderText("Chọn thư mục trước khi xuất ảnh")
    w.chk_batch = QCheckBox("Hàng loạt")
    w.btn_select_batch_dir = button("Nguồn…", call=w.select_batch_src_dir)
    w.btn_select_batch_dir.hide()
    w.chk_batch.toggled.connect(lambda checked: w.toggle_batch_mode())
    w.chk_batch.toggled.connect(w.btn_select_batch_dir.setVisible)
    footer = row(
        main,
        button("Lưu vào", "folder", w.choose_dest),
        w.drive_combo,
        w.chk_batch,
        w.btn_select_batch_dir,
        w.btn,
    )
    footer.setStretch(1, 1)
    footer.setContentsMargins(15, 9, 15, 4)
    w.status = QLabel()
    w.status.setContentsMargins(15, 2, 15, 5)
    w.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    main.addWidget(w.status)
    for seq, func in [
        ("Ctrl+,", w.settings.exec),
        ("Ctrl+O", w._pick_preview_images),
        ("Ctrl+R", w.run_process),
        ("Ctrl+Z", lambda: w.step(-1)),
        ("Ctrl+Y", lambda: w.step(1)),
        ("Ctrl+0", lambda: w.canvas.adjust(0)),
    ]:
        QShortcut(seq, w, activated=func)
    w.locked_controls = [
        w.chk_batch,
        w.btn_select_batch_dir,
        footer.itemAt(0).widget(),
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
QFrame#canvas {background:@canvas;}
QLabel,QCheckBox,QSlider {background:transparent;}
QPushButton,QLineEdit,QSpinBox,QComboBox {border:1px solid @border;border-radius:5px;padding:5px 9px;background:@input;min-height:19px;}
QPushButton:hover {border-color:#1674d6;background:@bar;}
QPushButton:disabled {color:#8597ac;}
QPushButton#blue,QPushButton#segBtn:checked {background:#076acb;color:white;border-color:#0560b6;}
QPushButton#brand {font-size:17px;font-weight:bold;border:none;background:transparent;}
QPushButton#runButton {background:#d75500;color:white;font-weight:bold;font-size:16px;padding:5px 18px;border:none;}
QPushButton#runButton:hover {background:#e56406;}
QSlider {min-height:23px;}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#b7c3d3;}
QSlider::sub-page:horizontal {background:#076bc8;border-radius:2px;}
QSlider::handle:horizontal {width:16px;background:#066ccf;margin:-6px 0;border-radius:8px;}
QCheckBox::indicator {background:@input;border:1px solid #98abc0;width:17px;height:17px;border-radius:4px;}
QCheckBox::indicator:checked {background:#006bca;image:url("@tick");}
QSpinBox::up-button,QSpinBox::down-button {width:18px;height:13px;border:none;}
QSpinBox::up-arrow {image:url("@up");width:11px;height:10px;}
QSpinBox::down-arrow {image:url("@down");width:11px;height:10px;}
QComboBox::drop-down {border:none;width:21px;}
QComboBox::down-arrow {image:url("@down");width:14px;height:14px;}
""".replace("@text", theme["text"])
        .replace("@bg", theme["bg"])
        .replace("@input", theme["input_bg"])
        .replace("@border", theme["border"])
        .replace("@bar", theme["titlebar"])
        .replace("@canvas", "#e1e9f3" if theme["input_bg"] == "#ffffff" else theme["titlebar_hover"])
        .replace("@tick", (ICONS / "check.svg").as_posix())
        .replace("@up", (ICONS / "up.svg").as_posix())
        .replace("@down", (ICONS / "down.svg").as_posix())
    )
