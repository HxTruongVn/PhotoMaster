"""Manage launch shortcuts independently of photo processing and documents."""

from pathlib import Path
from PySide6.QtCore import QProcess, QLockFile
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QLabel,
)
from photomaster.core.external_apps import command
from .preferences import load, write


class ExternalApps(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.setWindowTitle("Ứng dụng ngoài")
        self.resize(480, 350)
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Chọn ứng dụng để mở. Photo Master không gửi ảnh hoặc dữ liệu dự án."))
        self.list = QListWidget()
        box.addWidget(self.list)
        form = QFormLayout()
        box.addLayout(form)
        self.name = QLineEdit()
        form.addRow("Tên", self.name)
        self.target = self.picker(form, "Ứng dụng", "Ứng dụng (*.py *.pyw *.exe)")
        self.python = self.picker(form, "Python riêng", "Python (python*.exe python python3 pythonw)")
        self.python.setPlaceholderText("Tự tìm nếu để trống")
        self.target.textChanged.connect(
            lambda text: self.python.setEnabled(not text.lower().endswith(".exe"))
        )
        row = QHBoxLayout()
        box.addLayout(row)
        self.buttons = []
        for label, fn in [
            ("Thêm", lambda: self.commit("add")),
            ("Lưu sửa", lambda: self.commit("edit")),
            ("Xóa", lambda: self.commit("remove")),
            ("Mở ứng dụng", self.launch),
            ("Đóng", self.accept),
        ]:
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            row.addWidget(b)
            self.buttons.append(b)
        self.list.currentRowChanged.connect(self.select)
        self.list.itemDoubleClicked.connect(lambda *_: self.launch())

    def picker(self, form, title, pattern):
        line = QLineEdit()
        line.setClearButtonEnabled(True)
        btn = QPushButton("Chọn…")
        btn.setAutoDefault(False)

        def choose():
            path, _ = QFileDialog.getOpenFileName(self, title, line.text(), pattern)
            if path:
                line.setText(path)
                if line is self.target and not self.name.text().strip():
                    self.name.setText(Path(path).stem)

        btn.clicked.connect(choose)
        row = QHBoxLayout()
        row.addWidget(line)
        row.addWidget(btn)
        form.addRow(title, row)
        return line

    def showEvent(self, event):
        super().showEvent(event)
        self.path = self.parent().preferences.path.with_name("external_apps.json")
        try:
            self.reload()
        except (ValueError, OSError) as exc:
            self.setEnabled(False)
            QMessageBox.warning(self, "Danh sách ứng dụng", str(exc))

    def read(self):
        items = load(self.path).get("apps", [])
        if not isinstance(items, list) or not all(
            isinstance(a, dict) and all(isinstance(a.get(k), str) for k in ("name", "path", "python"))
            for a in items
        ):
            raise ValueError("Danh sách ứng dụng không hợp lệ.")
        return items

    def reload(self, index=0):
        self.items = self.read()
        self.list.clear()
        self.list.addItems([a["name"] for a in self.items])
        index = min(index, len(self.items) - 1)
        self.list.setCurrentRow(index)
        self.select(index)

    def select(self, i):
        a = self.items[i] if i >= 0 else {}
        for ctrl, key in [(self.name, "name"), (self.target, "path"), (self.python, "python")]:
            ctrl.setText(a.get(key, ""))
        for b in self.buttons[1:4]:
            b.setEnabled(i >= 0)

    def commit(self, mode):
        i = self.list.currentRow()
        if mode != "add" and i < 0:
            return
        try:
            items = self.items.copy()
            if mode == "remove":
                if (
                    QMessageBox.question(
                        self,
                        "Gỡ khỏi danh sách",
                        f"Gỡ {items[i]['name']}? Tệp ứng dụng vẫn được giữ nguyên.",
                    )
                    != QMessageBox.Yes
                ):
                    return
                items.pop(i)
            else:
                name = self.name.text().strip()
                target = self.target.text().strip()
                runtime = self.python.text().strip() if self.python.isEnabled() else ""
                command(target, runtime)
                if mode == "add":
                    i = len(items)
                if not name or any(
                    a["name"].casefold() == name.casefold() for j, a in enumerate(items) if i != j
                ):
                    raise ValueError("Hãy nhập tên khác, không trùng tên đã lưu.")
                items[i : i + 1] = [dict(name=name, path=target, python=runtime)]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            lock = QLockFile(str(self.path) + ".lock")
            if not lock.tryLock(0):
                raise ValueError("Danh sách đang được cập nhật. Thử lại sau.")
            try:
                if self.read() != self.items:
                    self.reload()
                    raise ValueError("Danh sách vừa được thay đổi ở cửa sổ khác. Hãy chọn lại.")
                write(self.path, dict(version=1, apps=items))
            finally:
                lock.unlock()
            self.reload(i)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Ứng dụng ngoài", str(exc))

    def launch(self):
        i = self.list.currentRow()
        if i < 0:
            return
        a = self.items[i]
        try:
            if a["path"] != self.target.text().strip() or a["python"] != self.python.text().strip():
                raise ValueError("Lưu thay đổi trước khi mở ứng dụng.")
            args = command(a["path"], a["python"])
            ok, _ = QProcess.startDetached(args[0], args[1:], str(Path(args[-1]).parent))
            if not ok:
                raise OSError("Không mở được ứng dụng. Kiểm tra đường dẫn và quyền chạy.")
            self.accept()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Ứng dụng ngoài", str(exc))
