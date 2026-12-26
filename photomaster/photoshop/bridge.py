"""Document operations over the UXP transport."""

import json
import threading
import time
from pathlib import Path


from photomaster.runtime import _stop_requested

from .websocket_server import _UxpWsServer


def is_modal_error(error):
    message = str(error).casefold()
    return any(
        part in message
        for part in (
            "host is in a modal state",
            "photoshop is in a modal state",
            "host is in modal state",
            "photoshop is in modal state",
        )
    )


def _wait_file(path, timeout=20.0):
    path = Path(path)
    deadline = time.time() + timeout
    old_size = -1
    stable = 0
    while time.time() < deadline:
        if _stop_requested():
            raise InterruptedError("Đã dừng theo yêu cầu.")
        if path.exists():
            try:
                size = path.stat().st_size
                if size > 0 and size == old_size:
                    stable += 1
                    if stable >= 2:
                        return
                else:
                    stable = 0
                old_size = size
            except OSError:
                pass
        time.sleep(0.1)
    raise TimeoutError(f"Photoshop không tạo file đúng hạn: {path}")


class PhotoshopBridge:
    on_slow = None
    SLOW_AFTER = (15.0, 35.0, 65.0)

    @staticmethod
    def start_server(on_connection_changed=None, on_show_app=None, on_document_changed=None):
        srv = _UxpWsServer.get()
        if on_connection_changed is not None:
            srv.on_connection_changed = on_connection_changed
        if on_show_app is not None:
            srv.on_show_app = on_show_app
        srv.on_document_changed = on_document_changed
        srv.start()

    @staticmethod
    def is_connected():
        return _UxpWsServer.get().is_connected()

    @staticmethod
    def abort_current():
        _UxpWsServer.get().send_abort()

    @staticmethod
    def shutdown_server():
        _UxpWsServer.get().shutdown()

    def __init__(self):
        self._server = _UxpWsServer.get()
        self._server.start()

    def _watchdog(self, job_id, t0, stop):
        for limit in self.SLOW_AFTER:
            if stop.wait(max(0.0, limit - (time.time() - t0))):
                return
            if _stop_requested():
                return
            callback = PhotoshopBridge.on_slow
            if callback:
                try:
                    callback(job_id, int(time.time() - t0))
                except Exception:
                    pass

    def run_pipeline(self, job_id, items, config, settle_delay=0.05, timeout=45.0):
        t0 = time.time()
        stop = threading.Event()
        threading.Thread(target=self._watchdog, args=(job_id, t0, stop), daemon=True).start()
        try:
            result = self._server.request_pipeline(job_id, items, config, timeout=timeout)
            if settle_delay > 0 and not _stop_requested():
                time.sleep(settle_delay)
            return result
        finally:
            stop.set()

    def active_info(self):
        raw = self.run_pipeline(
            "docinfo", ["doc_info"], {"returnInfo": True}, settle_delay=0, timeout=10
        )
        if not raw.startswith("{") or json.loads(raw).get("bridge") != 8:
            raise RuntimeError("Cần cập nhật PhotoMaster Bridge 4.3.5 bằng Setup.")
        return json.loads(raw)

    def selection_mask(self, key, size):
        from tempfile import TemporaryDirectory
        from PIL import Image
        from photomaster.runtime import data_dir

        with TemporaryDirectory(dir=data_dir()) as folder:
            path = Path(folder) / "selected.raw"
            cfg = dict(expectedId=key[0], state=key[1], path=str(path))
            meta = json.loads(self.run_pipeline("selection", ["read_selection"], cfg, timeout=30))
            if (meta["id"], meta["state"]) != key or (meta["width"], meta["height"]) != size:
                raise ValueError("Vùng chọn và ảnh xem trước không khớp.")
            x, y, w, h = (meta[k] for k in ("x", "y", "w", "h"))
            if (
                not all(type(n) is int for n in (x, y, w, h))
                or min(x, y) < 0
                or min(w, h) < 1
                or x + w > size[0]
                or y + h > size[1]
                or path.stat().st_size != w * h
            ):
                raise ValueError("Kích thước mask Photoshop không hợp lệ.")
            mask = Image.new("L", size)
            mask.paste(Image.frombytes("L", (w, h), path.read_bytes()), (x, y))
            if not mask.getbbox():
                raise ValueError("Vùng chọn trống.")
            return mask

    def open_document(self, path):
        src = Path(path).resolve()
        if not src.is_file():
            raise FileNotFoundError(str(src))
        self.active_info()  # verify matching bridge before opening anything
        raw = self.run_pipeline(
            "open",
            ["open_src", "require_doc", "doc_info"],
            {"srcPath": str(src), "returnInfo": True},
            timeout=60,
        )
        info = json.loads(raw)
        if not info.get("id"):
            raise RuntimeError("Photoshop chưa mở được ảnh")
        return info

    def thumbnail(self, dest, key):
        """Preview-only. The RGB or PNG here must never enter ImageCache."""
        from PIL import Image

        raw = self.run_pipeline(
            "thumbnail", ["BACKUP"],
            dict(quick=True, srgb=True, expectedId=key[0], state=key[1],
                 backupPath=str(dest.resolve())), timeout=20, settle_delay=0,
        )
        meta = json.loads(raw)
        if meta.get("state") != key[1]:
            raise ValueError("Ảnh đã thay đổi khi lấy ảnh nhỏ.")
        if meta.get("rgb"):
            size = meta["w"], meta["h"]
            if any(type(n) is not int or not 0 < n <= 1280 for n in size):
                raise ValueError("Kích thước ảnh xem nhanh không hợp lệ.")
            if dest.stat().st_size != size[0]*size[1]*3:
                raise ValueError("Thiếu dữ liệu ảnh xem nhanh.")
            image = Image.frombytes("RGB", size, dest.read_bytes())
        else:
            with Image.open(dest) as png:
                if png.format != "PNG" or max(png.size) > 1280:
                    raise ValueError("Ảnh xem nhanh không hợp lệ.")
                image = png.convert("RGB")
        image.thumbnail((640, 640), Image.Resampling.LANCZOS)
        return image

    def snapshot(self, dest, doc_id):
        raw = self.run_pipeline(
            "snapshot",
            ["BACKUP"],
            {"quick": False, "srgb": True, "expectedId": doc_id, "backupPath": str(dest.resolve())},
            timeout=150,
        )
        meta = json.loads(raw or "{}")
        _wait_file(dest, timeout=10)
        return meta.get("state")
