"""Explicit round trip to a temporary Photoshop document. No changes to source layers."""

import json
import threading
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt, QEvent, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QInputDialog

from photomaster.runtime import data_dir
from .bridge import PhotoshopBridge


class Exchange:
    def __init__(self, key, mask, name):
        self.key, self.mask, self.name = key, mask, name
        self.ticket = uuid.uuid4().hex
        self.pair = None

    def call(self, command, **data):
        cfg = dict(ticket=self.ticket, **(self.pair or {}), **data)
        reply = PhotoshopBridge().run_pipeline(command, [command], cfg, timeout=25, settle_delay=0)
        return json.loads(reply)

    def start(self):
        with TemporaryDirectory(dir=data_dir()) as folder:
            path = Path(folder) / "mask.raw"
            path.write_bytes(self.mask.tobytes())
            w, h = self.mask.size
            pair = self.call("mask_start", expectedId=self.key[0], state=self.key[1],
                             w=w, h=h, path=str(path), name=self.name)
        if (pair["source"], pair["state"]) != self.key or pair["copy"] == self.key[0] or (
            pair["w"], pair["h"]
        ) != self.mask.size:
            raise ValueError("Thông tin bản sao không khớp.")
        self.pair = pair

    def read(self, sample):
        with TemporaryDirectory(dir=data_dir()) as folder:
            path = Path(folder) / "mask.raw"
            meta = self.call("mask_read", path=str(path), sample=sample)
            size = meta["w"], meta["h"]
            if (any(type(v) is not int or v <= 0 for v in size)
                    or (sample and max(size) > 400) or (not sample and size != self.mask.size)
                    or any(meta[k] != self.pair[k] for k in ("copy", "layer"))
                    or path.stat().st_size != size[0] * size[1]):
                raise ValueError("Sai lớp hoặc kích thước mask.")
            mask = Image.frombytes("L", size, path.read_bytes())
            if not sample and not mask.getbbox():
                raise ValueError("Mask trống. Hãy tô lại vùng giữ.")
            return mask, meta["revision"]


def apply_region(stack, index, mask):
    layer = stack.layers[index]
    box = mask.getbbox()
    x, y, r, b = layer.box
    if not box or box[0] < x or box[1] < y or box[2] > r or box[3] > b:
        raise ValueError("Mask vượt vùng có dữ liệu của lớp. Thu vùng tô lại hoặc tạo lớp mới.")
    return stack.update(index, mask=mask.crop(layer.box))


class MaskDialog(QDialog):
    completed = Signal(str, object)

    def __init__(self, owner, exchange, prepare):
        super().__init__(owner)
        self.exchange, self.prepare = exchange, prepare
        self.manual = owner._manual_sync
        self.busy = False
        self.result_data = None
        self.setWindowTitle("Sửa mask trong Photoshop")
        layout = QVBoxLayout(self)
        self.tip = QLabel("Trong Photoshop, tô đen để bỏ, tô trắng để giữ trên Layer Mask của "
                          "bản PM Mask. Chỉ mask được nhận lại. Khi áp dụng, bản tạm sẽ đóng.")
        self.tip.setWordWrap(True)
        layout.addWidget(self.tip)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignCenter)
        self.picture.setFixedSize(400, 270)
        layout.addWidget(self.picture)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.buttons = []
        for title, action in [("Cập nhật", "sample"), ("Hủy", "cancel"), ("Nhận và đóng bản tạm", "apply")]:
            btn = QPushButton(title)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda checked=False, op=action: self.submit(op))
            row.addWidget(btn)
            self.buttons.append(btn)
        self.completed.connect(self.done_work)
        self.draw(exchange.mask)
        self.submit("start")

    def draw(self, mask):
        small = mask.copy()
        small.thumbnail((400, 270))
        image = QImage(small.tobytes(), small.width, small.height, small.width, QImage.Format_Grayscale8)
        self.picture.setPixmap(QPixmap.fromImage(image.copy()))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and not getattr(self, "manual", True):
            QTimer.singleShot(180, self, self.on_return)

    def on_return(self):
        if self.isVisible() and self.isActiveWindow() and self.exchange.pair and not self.busy:
            self.submit("sample")

    def reject(self):
        if self.busy:
            if not self.stopping:
                self.stopping = True
                self.message.setText("Đang dừng thao tác…")
                PhotoshopBridge.abort_current()
            return
        if self.exchange.pair:
            self.submit("cancel")
        else:
            super().reject()

    def submit(self, op):
        if self.busy:
            if op == "cancel":
                self.reject()
            return
        self.busy, self.stopping = True, False
        self.buttons[0].setEnabled(False)
        self.buttons[2].setEnabled(False)
        self.message.setText("Đang trao đổi mask với Photoshop…")
        ex = self.exchange

        def worker():
            try:
                result = None
                if op == "start":
                    ex.start()
                elif op == "sample":
                    result = ex.read(True)[0]
                elif op == "apply":
                    mask, revision = ex.read(False)
                    result = self.prepare(mask)
                    if self.stopping:
                        raise InterruptedError()
                    if not ex.call("mask_finish", apply=True, revision=revision)["applied"]:
                        raise ValueError("Chưa xác nhận mask.")
                else:
                    result = ex.call("mask_finish", apply=False)
            except Exception as exc:
                result = exc
            self.completed.emit(op, result)

        threading.Thread(target=worker, daemon=True).start()

    def done_work(self, op, result):
        self.busy = False
        for btn in self.buttons:
            btn.setEnabled(True)
        if op == "cancel":
            if isinstance(result, Exception) or result.get("kept"):
                self.parent().set_status("Không áp dụng. Kiểm tra bản PM Mask còn mở trong PS.", "orange")
            super().reject()
        elif isinstance(result, Exception):
            text = str(result) or "Đã dừng."
            if op == "start":
                self.parent().set_status(text, "orange")
                super().reject()
            else:
                self.message.setText(text)
        elif op == "apply":
            self.result_data = result
            self.accept()
        else:
            if op == "sample":
                self.draw(result)
            self.message.setText("Đang sửa · " + self.exchange.name)


def exchange_mask(owner, key, base):
    session = owner.session
    options = [("Chủ thể", None, None)]
    for field in ("automatic", "layer_stack"):
        stack = getattr(session, field)
        if stack and stack.identity == key:
            for i, layer in enumerate(stack.layers):
                # Warped masks belong to a different coordinate system.
                if not stack.warp and stack.extension is None and not (
                    field == "layer_stack" and session.automatic and session.automatic.warp
                ):
                    options.append((f"{len(options)} · {layer.name}", field, i))
    owner._editing_mask = True
    try:
        chosen = options[0]
        if len(options) > 1:
            labels = [opt[0] for opt in options]
            label, ok = QInputDialog.getItem(owner, "Sửa mask trong Photoshop", "Lớp cần sửa", labels, 0, False)
            if not ok:
                return
            chosen = options[labels.index(label)]
        name, field, index = chosen
        saved = session.edited_mask(key)
        alpha = Image.fromarray(saved if saved is not None else base)
        entry = session.sources.get(key)
        size = session.preview.shape[1::-1]
        auto, manual = session.automatic, session.layer_stack
        if field:
            stack = getattr(session, field)
            layer = stack.layers[index]
            alpha = Image.new("L", stack.size)
            alpha.paste(layer.mask, layer.box)
            if not entry:
                owner.set_status("Hãy lấy lại ảnh gốc trước khi sửa lớp.", "orange")
                return

        def prepare(mask):
            if not field:
                return np.array(mask)
            updated = apply_region(stack, index, mask)
            a = updated if field == "automatic" else auto
            m = updated if field == "layer_stack" else manual
            source = entry.rgb()
            if a:
                a, source = a.replay(source)
            if m:
                m, source = m.replay(source)
            return a, m, source.resize(size, Image.Resampling.LANCZOS)

        dlg = MaskDialog(owner, Exchange(key, alpha, name), prepare)
        try:
            if not dlg.exec() or owner.edit_key() != key or owner._is_closing:
                return
            owner.record()
            if field:
                session.automatic, session.layer_stack, session.layer_preview = dlg.result_data
            else:
                session.mask_edit = (key, dlg.result_data)
            session.proof_cache = session.caf_patch = None
            owner._cancel_quick(clear=True)
            owner.refresh_edits()
            owner.record()
        finally:
            dlg.deleteLater()
    finally:
        owner._editing_mask = False
        owner._needs_check = True
    owner._on_tune_preview_changed()
    owner.set_status("Đã nhận mask từ Photoshop · " + name, "green")
