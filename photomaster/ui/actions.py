"""Window-local shortcuts and transient help for the three action bars."""

from PIL import Image
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import QAbstractButton, QMenu, QMessageBox


def image_info(w):
    native = getattr(w, "_native_info", None)
    if native and native[0] == w.edit_key() and native[1] and native[2]:
        size = f"{native[1]} × {native[2]} px"
    else:
        source = w.session.sources.get(w.edit_key())
        if source is None:
            w.set_status("Mở ảnh trước khi xem thông tin.", "orange")
            return
        try:
            # Read only the snapshot header, not the entire original or a fresh PS export.
            with Image.open(source.path) as image:
                size = f"{image.width} × {image.height} px"
        except OSError:
            w.set_status("Ảnh đệm không còn khả dụng. Hãy nạp lại ảnh.", "orange")
            return
    dialog = QMessageBox(w)
    dialog.setWindowTitle("Thông tin ảnh")
    dialog.setTextFormat(Qt.PlainText)
    dialog.setText(w.filename.text())
    origin = "Tệp trên máy" if w.local else "Tài liệu Photoshop"
    dialog.setInformativeText(f"Nguồn · {origin}\nKích thước ảnh nguồn · {size}")
    dialog.exec()


def source_menu(w, owner):
    menu = QMenu(owner)
    owner.setMenu(menu)
    for label, key, hint, callback in (
        ("Lưu phiên chỉnh sửa…", "Ctrl+S", "Lưu lớp và thông số của ảnh này vào .pmproj", lambda: w.project(True)),
        ("Khôi phục phiên chỉnh sửa…", "Ctrl+L", "Mở lại .pmproj trên đúng ảnh gốc", lambda: w.project(False)),
        ("Thông tin ảnh", "Ctrl+I", "Xem tên và kích thước ảnh nguồn", lambda: image_info(w)),
    ):
        action = menu.addAction(label)
        action.setShortcut(key)
        action.setAutoRepeat(False)
        action.setToolTip(f"{hint}  ·  {key}")

        def invoke(checked=False, fn=callback):
            if owner.isEnabled() and not w.is_mini and not w._preview_grabbing:
                fn()

        action.triggered.connect(invoke)
        w.addAction(action)
    menu.aboutToHide.connect(lambda: w.hints.clear())
    menu.hovered.connect(lambda a: w.hints.show(menu, a.toolTip()))


class Hints(QObject):
    """Show temporary help without writing over progress, errors or their tooltips."""

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.active = None

    def show(self, source, text):
        if text and not self.w.is_mini:
            self.active = source
            self.w.status_bar.showMessage(text)

    def clear(self):
        self.active = None
        self.w.status_bar.clearMessage()

    def eventFilter(self, target, event):
        kind = event.type()
        if kind == QEvent.Enter:
            self.show(target, target.toolTip())
        elif kind in (QEvent.Leave, QEvent.Hide, QEvent.MouseButtonPress) and target is self.active:
            self.clear()
        return False


def install(w):
    w.hints = Hints(w)
    source_menu(w, w.more)
    for root in (w.title_bar, w.main_container):
        for item in root.findChildren(QAbstractButton):
            if item.window() is w:
                item.installEventFilter(w.hints)

    def bind(control, hint, *keys):
        control.setToolTip(hint + ("  ·  " + " / ".join(keys) if keys else ""))
        for key in keys:
            shortcut = QShortcut(key, w)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda: None if w.is_mini else control.click())

    w.compare_btn.setToolTip("Giữ để xem ảnh gốc  ·  F3")
    bind(w.btn_pick_preview, "Mở ảnh từ máy", "Ctrl+O")
    bind(w.settings_btn, "Mở cài đặt", "Ctrl+,")
    bind(w.btn_main_toggle, "Chuyển giữa cửa sổ đầy đủ và Mini")
    bind(w.btn_select_batch_dir, "Chọn thư mục ảnh nguồn để xử lý hàng loạt")
    bind(w.more, "Lưu, khôi phục phiên chỉnh sửa hoặc xem thông tin ảnh")
    bind(w.undo_btn, "Hoàn tác chỉnh sửa", "Ctrl+Z")
    bind(w.redo_btn, "Làm lại chỉnh sửa", "Ctrl+Y", "Ctrl+Shift+Z")
    bind(w.zoom_out, "Thu nhỏ ảnh xem trước", "Ctrl+-")
    bind(w.zoom_in, "Phóng to ảnh xem trước", "Ctrl++", "Ctrl+=")
    bind(w.fit, "Vừa khung xem trước", "Ctrl+0")
    bind(w.edit_mask_btn, "Sửa vùng giữ lại và loại bỏ khi tách nền", "Ctrl+M")
    bind(w.destination, "Chọn thư mục lưu ảnh", "Ctrl+D")
    bind(w.chk_auto_level, "Căn thẳng ảnh theo trục mắt")
    bind(w.chk_cut, "Tách chủ thể và thay màu nền")
    bind(w.physical, "Giữ đúng kích thước in theo mm")
    bind(w.region_btn, "Tạo và điều chỉnh các lớp trong vùng đã chọn")
    bind(w.auto_btn, "Tinh chỉnh chân dung, trang phục và preset")
    bind(w.review_btn, "Xem những ảnh cần kiểm tra sau khi xử lý")
    bind(w.chk_batch, "Bật hoặc tắt xử lý hàng loạt", "Ctrl+B")
    bind(w.external_button, "Mở hoặc quản lý ứng dụng ngoài", "Ctrl+Shift+E")
    bind(w.btn, "Xuất ảnh  ·  F2", "Ctrl+R")
    if not w.local:
        bind(w.import_mask_btn, "Dùng vùng chọn đang có trong Photoshop để tạo lớp")
        bind(w.btn_grab_ps, "Nạp lại tài liệu đang mở trong Photoshop", "Ctrl+Shift+O")
    bind(w.ps_render, "Dựng thử ở kích thước xuất với bộ xử lý đã chọn", "Ctrl+P")
    for label, item in w.bg_mode._buttons.items():
        item.setToolTip("Chọn màu nền · " + label)
    for item in w.sections.values():
        item.setToolTip("Mở hoặc thu gọn nhóm " + item.accessibleName().lower())
