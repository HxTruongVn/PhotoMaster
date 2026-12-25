import atexit
import base64
import ctypes
import gc
import glob
import hashlib
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
import winreg
from pathlib import Path
from string import Template

import cv2
import mediapipe as mp
import numpy as np
import win32api
import win32con
import win32event
import win32gui
import winerror
from PIL import Image, ImageGrab
from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class UiSignals(QObject):
    call = Signal(object, object)
    delayed_call = Signal(int, object, object)


APP_DIR = Path(__file__).resolve().parent
LOCAL_MODE = globals().get("LOCAL_MODE", False)
if LOCAL_MODE:
    import portrait_mask
    from local_render import read_rgb, render, save_jpeg
_BASE_TMP = APP_DIR if str(APP_DIR).isascii() else Path(tempfile.gettempdir())
RUNTIME_DIR = _BASE_TMP / ("photo_master_local_tmp" if LOCAL_MODE else "photo_master_tmp")
DATA_DIR = RUNTIME_DIR / "data"

UXP_WS_HOST = "127.0.0.1"
UXP_WS_PORT = 8765
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

_APP_CLOSING = threading.Event()
_CANCEL_RUN = threading.Event()

_SINGLE_INSTANCE_MUTEX_NAME = "Global\\PhotoMasterPySide6SingleInstance"
if LOCAL_MODE:
    _SINGLE_INSTANCE_MUTEX_NAME += "_Local"
_WINDOW_TITLE_FOR_ACTIVATION = "PHOTO MASTER LOCAL" if LOCAL_MODE else "PHOTO MASTER"

SPEC_DEFAULT = {
    "13x18":             {"w": 1500, "h": 2126, "dist": 0.20, "y": 0.67, "h_mm": 180.0, "strict": False, "head_min": 85.0, "head_max": 120.0},
    "Quân Phục":         {"w": 1500, "h": 2126, "dist": 0.17, "y": 0.60, "h_mm": 180.0, "strict": False, "head_min": 85.0, "head_max": 120.0},
    "(4x6)phổ thông ":   {"w": 472,  "h": 709,  "dist": 0.20, "y": 0.67, "h_mm": 60.0,  "strict": False, "head_min": 32.0, "head_max": 44.0},
    "VN Passport (4x6)": {"w": 1200, "h": 1800, "dist": 0.25, "y": 0.62, "h_mm": 60.0,  "strict": True,  "head_min": 36.0, "head_max": 45.0},
    "MỸ (5x5)":          {"w": 1200, "h": 1200, "dist": 0.25, "y": 0.48, "h_mm": 50.8,  "strict": True,  "head_min": 25.0, "head_max": 35.0},
    "CHÂU ÂU (3.5x4.5)": {"w": 1050, "h": 1350, "dist": 0.25, "y": 0.55, "h_mm": 45.0,  "strict": True,  "head_min": 32.0, "head_max": 36.0},
    "China Visa":        {"w": 990,  "h": 1440, "dist": 0.25, "y": 0.60, "h_mm": 48.0,  "strict": True,  "head_min": 28.0, "head_max": 33.0},
    "Korea Visa":        {"w": 1050, "h": 1350, "dist": 0.25, "y": 0.58, "h_mm": 45.0,  "strict": True,  "head_min": 32.0, "head_max": 36.0},
    "Taiwan Visa":       {"w": 1050, "h": 1350, "dist": 0.25, "y": 0.65, "h_mm": 45.0,  "strict": True,  "head_min": 32.0, "head_max": 36.0},
    "ẤN ĐỘ  Visa (5x5)": {"w": 1500, "h": 1500, "dist": 0.25, "y": 0.50, "h_mm": 50.8,  "strict": True,  "head_min": 25.0, "head_max": 35.0},
    "Canada Visa (5x7)": {"w": 1500, "h": 2100, "dist": 0.25, "y": 0.58, "h_mm": 70.0,  "strict": True,  "head_min": 31.0, "head_max": 36.0},
}


def _stop_requested():
    return _APP_CLOSING.is_set() or _CANCEL_RUN.is_set()


def _bring_existing_window_to_front():
    try:
        hwnd = win32gui.FindWindow(None, _WINDOW_TITLE_FOR_ACTIVATION)
        if hwnd:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _ensure_single_instance():
    mutex = win32event.CreateMutex(None, False, _SINGLE_INSTANCE_MUTEX_NAME)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        _bring_existing_window_to_front()
        sys.exit(0)
    return mutex


_single_instance_mutex = _ensure_single_instance()
_cleaned_up = False


# ======================
# KIỂM TRA & KHỞI ĐỘNG PHOTOSHOP 2 CHIỀU
# ======================
class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def _is_photoshop_running():
    try:
        snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            return False
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            if not ctypes.windll.kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                return False
            while True:
                if entry.szExeFile.lower() == "photoshop.exe":
                    return True
                if not ctypes.windll.kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
        finally:
            ctypes.windll.kernel32.CloseHandle(snapshot)
    except Exception:
        pass
    return False


def _find_photoshop_exe():
    found = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), r"C:\Program Files"):
        if base:
            found.extend(glob.glob(os.path.join(base, "Adobe", "Adobe Photoshop*", "Photoshop.exe")))
    if found:
        return sorted(found)[-1]
    try:
        key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Photoshop.exe"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "")
            if os.path.exists(value):
                return value
    except Exception:
        pass
    return None


# ======================
# DỌN TÀI NGUYÊN & TIỆN ÍCH CHUNG
# ======================
def cleanup(retries=6, delay=0.12):
    for _ in range(retries):
        if not RUNTIME_DIR.exists():
            return
        shutil.rmtree(RUNTIME_DIR, ignore_errors=True)
        if not RUNTIME_DIR.exists():
            return
        time.sleep(delay)


def release_all_resources():
    global _single_instance_mutex, _cleaned_up
    if _cleaned_up:
        return
    _cleaned_up = True

    _APP_CLOSING.set()
    _CANCEL_RUN.set()

    try:
        if not LOCAL_MODE:
            PhotoshopBridge.shutdown_server()
    except Exception:
        pass

    _close_mediapipe_models()
    gc.collect()
    cleanup(retries=6, delay=0.1)

    if _single_instance_mutex is not None:
        try:
            win32api.CloseHandle(_single_instance_mutex)
        except Exception:
            pass
        _single_instance_mutex = None


def get_drives():
    drives = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for index in range(26):
        if bitmask & (1 << index):
            drives.append(chr(65 + index) + ":/")
    return drives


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


def _log_error(tag, error):
    try:
        with open(APP_DIR / "chinh_anh_ps_error.log", "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {tag}: {error}\n")
    except Exception:
        pass


def _show_worker_error(app, title, error):
    if _stop_requested() or isinstance(error, InterruptedError):
        return
    message = f"{title}: {error}"
    print(message)
    _log_error(title, error)
    try:
        app.after(0, lambda msg=message: QMessageBox.critical(app, "Lỗi xử lý", msg))
        app.after(0, app.reset_button)
        app.after(0, lambda msg=message: app.set_status(msg[:180], "red"))
    except Exception:
        pass


def try_parse_size(text, dpi):
    try:
        text = text.lower().strip()
        if "x" in text:
            w, h = text.split("x")
            w_cm, h_cm = float(w), float(h)
            h_mm = h_cm * 10.0
            return {
                "w": int((w_cm / 2.54) * dpi),
                "h": int((h_cm / 2.54) * dpi),
                "h_mm": h_mm,
                "strict": False,
                "head_min": round(h_mm * 0.62, 1),
                "head_max": round(h_mm * 0.80, 1),
            }
    except Exception:
        pass
    return None


def _downscale_preview_frame(rgb, max_side=640):
    h, w = rgb.shape[:2]
    m = max(h, w)
    if m <= max_side:
        return rgb.copy()
    scale = max_side / float(m)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA)


# ============================================================
# CẦU NỐI UXP WEBSOCKET THUẦN PYTHON (RFC 6455)
# ============================================================
class _UxpWsServer:
    _instance = None
    _init_lock = threading.Lock()

    @classmethod
    def get(cls):
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = cls(UXP_WS_HOST, UXP_WS_PORT)
            return cls._instance

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self._server_sock = None
        self._client_sock = None
        self._client_lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._connected = threading.Event()
        self._stop = threading.Event()
        self._pending = {}
        self._pending_lock = threading.Lock()
        self._last_step = "chưa có bước nào"
        self._started = False
        self.on_connection_changed = None
        self.on_trigger_run = None
        self.active_notice=None

    def is_connected(self):
        return self._connected.is_set()

    def _notify_connection(self, connected):
        cb = self.on_connection_changed
        if cb:
            try:
                cb(connected)
            except Exception:
                pass

    def start(self):
        if self._started:
            return
        self._stop.clear()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(2)
        srv.settimeout(0.5)
        self._server_sock = srv
        self._started = True
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def shutdown(self):
        self._stop.set()
        self.send_abort()
        self._close_client()
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except Exception:
                pass
            self._server_sock = None
        self._started = False

    def wait_connected(self, timeout=8.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if _stop_requested():
                raise InterruptedError("Đã dừng theo yêu cầu.")
            if self._connected.is_set():
                return True
            time.sleep(0.1)
        return False

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    @staticmethod
    def _recv_exact(sock, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                return None
            buf.extend(chunk)
        return bytes(buf)

    def _handshake(self, sock):
        sock.settimeout(5.0)
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 8192:
            chunk = sock.recv(1024)
            if not chunk:
                return False
            data += chunk
        header_text = data.decode("iso-8859-1", errors="ignore")
        ws_key = None
        for line in header_text.split("\r\n"):
            if line.lower().startswith("sec-websocket-key:"):
                ws_key = line.split(":", 1)[1].strip()
                break
        if not ws_key:
            return False
        accept = base64.b64encode(hashlib.sha1((ws_key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
        resp = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        )
        sock.sendall(resp.encode("ascii"))
        sock.settimeout(None)
        return True

    def _send_frame(self, sock, payload_bytes, opcode=0x1):
        length = len(payload_bytes)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", length))
        with self._send_lock:
            sock.sendall(bytes(header) + payload_bytes)

    def send_json(self, obj):
        with self._client_lock:
            sock = self._client_sock
        if sock is None:
            raise ConnectionError("Chưa kết nối tới plugin UXP 'PhotoMaster Bridge' trong Photoshop.")
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_frame(sock, data, opcode=0x1)

    def send_abort(self):
        try:
            self.send_json({"type": "abort"})
        except Exception:
            pass

    def _close_client(self, target_sock=None):
        was_connected = False
        with self._client_lock:
            if target_sock is not None and self._client_sock is not target_sock:
                return
            sock = self._client_sock
            self._client_sock = None
            was_connected = self._connected.is_set()
            self._connected.clear()
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass
        with self._pending_lock:
            for item in self._pending.values():
                item["response"] = {"ok": False, "error": "Mất kết nối WebSocket với Photoshop."}
                item["event"].set()
        if was_connected:
            self._notify_connection(False)

    def _read_message(self, sock):
        chunks = []
        while True:
            hdr = self._recv_exact(sock, 2)
            if not hdr:
                return None
            b1, b2 = hdr[0], hdr[1]
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                ext = self._recv_exact(sock, 2)
                if not ext:
                    return None
                length = struct.unpack("!H", ext)[0]
            elif length == 127:
                ext = self._recv_exact(sock, 8)
                if not ext:
                    return None
                length = struct.unpack("!Q", ext)[0]
            mask_key = self._recv_exact(sock, 4) if masked else None
            payload = self._recv_exact(sock, length) if length > 0 else b""
            if payload is None:
                return None
            if masked and mask_key:
                payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

            if opcode == 0x8:
                return None
            if opcode == 0x9:
                try:
                    self._send_frame(sock, payload, opcode=0xA)
                except Exception:
                    return None
                continue
            if opcode == 0xA:
                continue
            chunks.append(payload)
            if fin:
                return b"".join(chunks).decode("utf-8", errors="replace")

    def _handle_client(self, sock):
        try:
            if not self._handshake(sock):
                sock.close()
                return
        except Exception:
            try:
                sock.close()
            except Exception:
                pass
            return

        with self._client_lock:
            old_sock = self._client_sock
            self.active_notice=None
            self._client_sock = sock
            self._connected.set()
        if old_sock is not None:
            try:
                old_sock.close()
            except Exception:
                pass
        self._notify_connection(True)
        try:
            self.send_json({"type": "sync_path", "pyPath": str(Path(__file__).resolve())})
        except Exception:
            pass

        try:
            while not self._stop.is_set():
                text = self._read_message(sock)
                if text is None:
                    break
                try:
                    msg = json.loads(text)
                except Exception:
                    continue
                mtype = msg.get("type")
                req_id = msg.get("reqId")
                if mtype=="active_doc" and sock is self._client_sock:
                    self.active_notice=(int(msg.get("id") or 0),str(msg.get("name") or ""))
                elif mtype == "progress":
                    self._last_step = msg.get("step", "")
                elif mtype == "done" and req_id:
                    with self._pending_lock:
                        slot = self._pending.get(req_id)
                        if slot is not None:
                            slot["response"] = msg
                            slot["event"].set()
                elif mtype == "trigger_run":
                    cb = self.on_trigger_run
                    if cb:
                        try:
                            cb()
                        except Exception:
                            pass
        except Exception:
            pass
        finally:
            self._close_client(sock)

    def request_pipeline(self, job_id, items, config, timeout=45.0):
        if not self.wait_connected(timeout=8.0):
            raise ConnectionError(
                "Không thấy plugin 'PhotoMaster Bridge' kết nối.\n"
                "Hãy mở Photoshop > Plugins > PhotoMaster Bridge rồi thử lại."
            )
        req_id = uuid.uuid4().hex
        ev = threading.Event()
        slot = {"event": ev, "response": None}
        self._last_step = "đang gửi lệnh"
        with self._pending_lock:
            self._pending[req_id] = slot
        try:
            self.send_json({
                "type": "run_pipeline",
                "reqId": req_id,
                "jobId": job_id,
                "items": items,
                "config": config,
            })
            deadline = time.time() + timeout
            while not ev.is_set():
                if _stop_requested():
                    self.send_abort()
                    ev.wait(30.0)
                    raise InterruptedError("Đã dừng theo yêu cầu.")
                if time.time() > deadline:
                    self.send_abort()
                    raise TimeoutError(f"Photoshop phản hồi quá lâu sau {timeout:.0f}s tại bước: {self._last_step}")
                ev.wait(0.15)
            resp = slot["response"] or {}
            if resp.get("aborted"):
                raise InterruptedError("Đã dừng thao tác trong Photoshop.")
            if not resp.get("ok"):
                raise RuntimeError(resp.get("error") or "Lỗi không xác định từ UXP")
            return resp.get("result", "")
        finally:
            with self._pending_lock:
                self._pending.pop(req_id, None)


class PhotoshopBridge:
    on_slow = None
    SLOW_AFTER = (15.0, 35.0, 65.0)

    @staticmethod
    def start_server(on_connection_changed=None, on_trigger_run=None):
        srv = _UxpWsServer.get()
        if on_connection_changed is not None:
            srv.on_connection_changed = on_connection_changed
        if on_trigger_run is not None:
            srv.on_trigger_run = on_trigger_run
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
                self._server.send_abort()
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
        raw=self.run_pipeline("docinfo",["doc_info"],{"returnInfo":True},settle_delay=0,timeout=10)
        if not raw.startswith("{") or json.loads(raw).get("bridge")!=2:
            raise RuntimeError("Cần cập nhật plugin PhotoMaster Bridge 2.1.0 trong gói này.")
        return json.loads(raw)

    def open_document(self,path):
        src=Path(path).resolve()
        if not src.is_file(): raise FileNotFoundError(str(src))
        self.active_info()  # verify matching bridge before opening anything
        raw=self.run_pipeline("open",["open_src","require_doc","doc_info"],
                              {"srcPath":str(src),"returnInfo":True},timeout=60)
        info=json.loads(raw)
        if not info.get("id"): raise RuntimeError("Photoshop chưa mở được ảnh")
        return info

    def snapshot(self,dest,doc_id):
        raw=self.run_pipeline("snapshot",["BACKUP"],{"quick":True,"srgb":True,"expectedId":doc_id,"backupPath":str(dest.resolve())},timeout=35)
        meta=json.loads(raw or "{}")
        if meta.get("rgb"):
            return np.frombuffer(dest.read_bytes(),dtype=np.uint8).reshape(meta["h"],meta["w"],3).copy()
        _wait_file(dest,timeout=10)
        with Image.open(dest) as im:
            return np.array(im.convert("RGB"))

_MP_LOCK = threading.Lock()
_MP_FACE_MESH = None
_MP_SEGMENTER = None


def _get_face_mesh():
    global _MP_FACE_MESH
    if _MP_FACE_MESH is None:
        _MP_FACE_MESH = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=2,
            refine_landmarks=True,
        )
    return _MP_FACE_MESH


def _get_segmenter():
    global _MP_SEGMENTER
    if _MP_SEGMENTER is None:
        _MP_SEGMENTER = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=0 if LOCAL_MODE else 1)
    return _MP_SEGMENTER


_QUICK_SEGMENTER=None

def _quick_segment(rgb):
    global _QUICK_SEGMENTER
    with _MP_LOCK:
        if _stop_requested():
            raise InterruptedError()
        if _QUICK_SEGMENTER is None:
            _QUICK_SEGMENTER=mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=0)
        mask=_QUICK_SEGMENTER.process(rgb).segmentation_mask
        if mask is None:
            raise ValueError("MediaPipe không trả về mặt nạ")
        return mask.copy()


def _close_mediapipe_models():
    with _MP_LOCK:
        _close_models_locked()


def _close_models_locked():
    global _MP_FACE_MESH, _MP_SEGMENTER, _QUICK_SEGMENTER
    for model in (_MP_FACE_MESH, _MP_SEGMENTER, _QUICK_SEGMENTER):
        try:
            if model is not None:
                model.close()
        except Exception:
            pass
    _MP_FACE_MESH = None
    _MP_SEGMENTER = None
    _QUICK_SEGMENTER = None


def compute_eye_tilt_deg(lm_data):
    """Tính góc nghiêng trục 2 mắt (độ) từ dữ liệu landmark."""
    if not lm_data:
        return 0.0
    dx = float(lm_data["rx"]) - float(lm_data["lx"])
    dy = float(lm_data["ry"]) - float(lm_data["ly"])
    if abs(dx) < 1e-5 and abs(dy) < 1e-5:
        return 0.0
    return math.degrees(math.atan2(dy, dx))


def extract_preview_landmarks(frame_rgb):
    """Phát hiện 1 lần trên ảnh gốc để kéo thanh trượt xem trước mượt không cần chạy lại AI."""
    h, w = frame_rgb.shape[:2]
    with _MP_LOCK:
        if _stop_requested():
            raise InterruptedError("Đã dừng theo yêu cầu.")
        res = _get_face_mesh().process(frame_rgb)
    if not res.multi_face_landmarks:
        return None

    face_count = len(res.multi_face_landmarks)
    flm = res.multi_face_landmarks[0].landmark
    lx, ly = flm[468].x * w, flm[468].y * h
    rx, ry = flm[473].x * w, flm[473].y * h
    if lx > rx:
        lx, rx = rx, lx
        ly, ry = ry, ly

    cx_pt, cy_pt = flm[152].x * w, flm[152].y * h
    eye_mid_y = (ly + ry) * 0.5
    lower_face_h = max(10.0, cy_pt - eye_mid_y)
    top_y = max(0.0, eye_mid_y - lower_face_h * 0.96)

    return {
        "face_count": face_count,
        "lx": lx,
        "ly": ly,
        "rx": rx,
        "ry": ry,
        "top_y": top_y,
        "chin_y": cy_pt,
    }


def render_crop_box_preview(
    full_rgb,
    lm_data,
    spec,
    final_dist_pc,
    final_eye_y_pc,
    dx_norm=0.0,
    rot_deg=0.0,
    bright_delta=0,
    contrast_delta=0,
    max_tilt_deg=3.0,
):
    h, w = full_rgb.shape[:2]
    work = full_rgb.copy()

    if abs(rot_deg) > 0.01:
        mat = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), -float(rot_deg), 1.0)
        work = cv2.warpAffine(work, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    else:
        mat = None

    bright = float(bright_delta) * 1.2
    contrast = max(0.2, 1.0 + contrast_delta / 100.0)
    if abs(bright) > 0.01 or abs(contrast - 1.0) > 0.001:
        work = np.clip((work.astype(np.float32) - 127.5) * contrast + 127.5 + bright, 0, 255).astype(np.uint8)

    photo_h_mm = float(spec.get("h_mm", 45.0))
    min_head_mm = float(spec.get("head_min", 32.0))
    max_head_mm = float(spec.get("head_max", 36.0))
    strict_mode = bool(spec.get("strict", False))

    if lm_data is None:
        gray = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
        brightness = float(np.mean(gray))
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        return {
            "overlay_rgb": work,
            "strict": strict_mode,
            "head_mm": 0.0,
            "min_head_mm": min_head_mm,
            "max_head_mm": max_head_mm,
            "tilt_deg": 0.0,
            "offset_mm": 0.0,
            "brightness": round(brightness, 1),
            "sharpness": round(sharpness, 1),
            "checks": {
                "single_face": False,
                "head_size": False,
                "in_frame": False,
                "tilt": False,
                "centered": False,
                "brightness": 75.0 <= brightness <= 225.0,
                "sharpness": sharpness >= 35.0,
            },
        }

    def _xform_pt(px, py):
        if mat is None:
            return px, py
        nx = mat[0, 0] * px + mat[0, 1] * py + mat[0, 2]
        ny = mat[1, 0] * px + mat[1, 1] * py + mat[1, 2]
        return nx, ny

    lx, ly = _xform_pt(lm_data["lx"], lm_data["ly"])
    rx, ry = _xform_pt(lm_data["rx"], lm_data["ry"])
    _, top_y = _xform_pt((lx + rx) * 0.5, lm_data["top_y"])
    _, chin_y = _xform_pt((lx + rx) * 0.5, lm_data["chin_y"])

    eye_span = max(8.0, math.hypot(rx - lx, ry - ly))
    aspect = float(spec["w"]) / max(1.0, float(spec["h"]))

    crop_w = eye_span / max(0.05, float(final_dist_pc))
    crop_h = crop_w / max(0.2, aspect)

    eye_mid_x = (lx + rx) * 0.5
    eye_mid_y = (ly + ry) * 0.5

    x1 = eye_mid_x - crop_w * (0.5 + dx_norm)
    y1 = eye_mid_y - crop_h * float(final_eye_y_pc)
    x2 = x1 + crop_w
    y2 = y1 + crop_h

    ix1 = int(np.clip(round(x1), 0, w - 1))
    iy1 = int(np.clip(round(y1), 0, h - 1))
    ix2 = int(np.clip(round(x2), ix1 + 1, w))
    iy2 = int(np.clip(round(y2), iy1 + 1, h))

    crop_roi = work[iy1:iy2, ix1:ix2]
    gray_roi = cv2.cvtColor(crop_roi, cv2.COLOR_RGB2GRAY) if crop_roi.size > 0 else cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
    brightness = float(np.mean(gray_roi))
    sharpness = float(cv2.Laplacian(gray_roi, cv2.CV_64F).var())

    px_per_mm = crop_h / max(1.0, photo_h_mm)
    head_mm = max(0.0, (chin_y - top_y) / px_per_mm)
    tilt_deg = math.degrees(math.atan2(ry - ly, rx - lx))
    crop_cx = (x1 + x2) * 0.5
    offset_mm = (eye_mid_x - crop_cx) / px_per_mm

    in_frame = (top_y >= y1 + 0.015 * crop_h) and (chin_y <= y2 - 0.015 * crop_h) and (x1 <= lx) and (rx <= x2)
    head_ok = (min_head_mm <= head_mm <= max_head_mm) if strict_mode else (0.45 * photo_h_mm <= head_mm <= 0.85 * photo_h_mm)

    checks = {
        "single_face": lm_data["face_count"] == 1,
        "head_size": head_ok,
        "in_frame": in_frame,
        "tilt": abs(tilt_deg) <= max_tilt_deg,
        "centered": abs(offset_mm) <= (2.0 if strict_mode else 4.0),
        "brightness": 75.0 <= brightness <= 225.0,
        "sharpness": sharpness >= 35.0,
    }

    dimmed = (work.astype(np.float32) * 0.42).astype(np.uint8)
    dimmed[iy1:iy2, ix1:ix2] = work[iy1:iy2, ix1:ix2]
    overlay = dimmed

    thick = max(1, min(w, h) // 360)
    box_col = (46, 204, 113) if checks["head_size"] else (255, 200, 40)

    cv2.rectangle(overlay, (ix1, iy1), (ix2 - 1, iy2 - 1), box_col, thick + 1)

    mid_crop_x = int(np.clip(round(crop_cx), ix1, ix2 - 1))
    step = max(8, (iy2 - iy1) // 24)
    for y in range(iy1, iy2, step):
        cv2.line(overlay, (mid_crop_x, y), (mid_crop_x, min(iy2 - 1, y + step // 2)), (220, 220, 220), thick)

    eye_line_y = int(np.clip(round(eye_mid_y), iy1, iy2 - 1))
    cv2.line(overlay, (ix1 + 4, eye_line_y), (ix2 - 5, eye_line_y), (52, 152, 219), thick + 1)
    cv2.circle(overlay, (int(round(lx)), int(round(ly))), max(3, thick + 2), (52, 152, 219), -1)
    cv2.circle(overlay, (int(round(rx)), int(round(ry))), max(3, thick + 2), (52, 152, 219), -1)

    top_line_y = int(np.clip(round(top_y), iy1, iy2 - 1))
    chin_line_y = int(np.clip(round(chin_y), iy1, iy2 - 1))
    head_col = (46, 204, 113) if checks["head_size"] else (231, 76, 60)
    pad_x = max(6, int((ix2 - ix1) * 0.12))
    cv2.line(overlay, (ix1 + pad_x, top_line_y), (ix2 - pad_x, top_line_y), head_col, thick + 1)
    cv2.line(overlay, (ix1 + pad_x, chin_line_y), (ix2 - pad_x, chin_line_y), head_col, thick + 1)

    ruler_x = min(ix2 - 10, ix1 + pad_x)
    cv2.line(overlay, (ruler_x, top_line_y), (ruler_x, chin_line_y), head_col, thick + 1)
    font_scale = max(0.45, min(w, h) / 820.0)
    cv2.putText(
        overlay,
        f"{head_mm:.1f}mm",
        (ruler_x + 5, max(iy1 + 18, (top_line_y + chin_line_y) // 2)),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        head_col,
        thick + 1,
        cv2.LINE_AA,
    )

    return {
        "overlay_rgb": overlay,
        "strict": strict_mode,
        "head_mm": round(head_mm, 1),
        "min_head_mm": min_head_mm,
        "max_head_mm": max_head_mm,
        "tilt_deg": round(tilt_deg, 1),
        "offset_mm": round(offset_mm, 1),
        "brightness": round(brightness, 1),
        "sharpness": round(sharpness, 1),
        "checks": checks,
    }


def _guided_filter_gray(guide_gray, src, radius, eps=1e-3):
    ksize = (2 * radius + 1, 2 * radius + 1)
    mean_i = cv2.boxFilter(guide_gray, cv2.CV_32F, ksize)
    mean_p = cv2.boxFilter(src, cv2.CV_32F, ksize)
    mean_ip = cv2.boxFilter(guide_gray * src, cv2.CV_32F, ksize)
    cov_ip = mean_ip - mean_i * mean_p

    mean_ii = cv2.boxFilter(guide_gray * guide_gray, cv2.CV_32F, ksize)
    var_i = mean_ii - mean_i * mean_i

    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize)
    return mean_a * guide_gray + mean_b


STARTUP_LOG = APP_DIR / "chinh_anh_startup_error.log"


def _write_startup_error(error):
    try:
        STARTUP_LOG.write_text(traceback.format_exc(), encoding="utf-8")
    except Exception:
        pass
    try:
        QMessageBox.critical(
            None,
            "Lỗi khởi động",
            f"Không thể khởi động Photo Master.\n\n{error}\n\nChi tiết đã ghi vào:\n{STARTUP_LOG}",
        )
    except Exception:
        pass


try:
    cleanup()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    atexit.register(release_all_resources)
except Exception as _startup_error:
    _write_startup_error(_startup_error)
    raise

import studio_ui
from local_render import render, transform_frame

THEMES = {
    "Sáng": dict(
        bg="#f4f5f7", text="#2b2b2b", titlebar="#e3e7ec", titlebar_hover="#d3d9e0",
        accent="#1f6aa5", accent_hover="#3a7ebf", accent_press="#144870",
        btn_text="#ffffff", btn_text_soft="#2b2b2b",
        disabled_bg="#d5d8dc", disabled_text="#9a9a9a",
        input_bg="#ffffff", border="#c7ccd1",
    ),
    "Tối": dict(
        bg="#2b2b2b", text="#dce4ee", titlebar="#2c3e50", titlebar_hover="#34495e",
        accent="#1f6aa5", accent_hover="#3a7ebf", accent_press="#103958",
        btn_text="#ffffff", btn_text_soft="#ffffff",
        disabled_bg="#555555", disabled_text="#9a9a9a",
        input_bg="#343638", border="#565b5e",
    ),
    "Xanh dương": dict(
        bg="#16232f", text="#dcebf7", titlebar="#0e3352", titlebar_hover="#154870",
        accent="#1e88e5", accent_hover="#42a5f5", accent_press="#1565c0",
        btn_text="#ffffff", btn_text_soft="#ffffff",
        disabled_bg="#33465a", disabled_text="#87a2b8",
        input_bg="#1e3348", border="#2f4c68",
    ),
    "Xanh lá": dict(
        bg="#182b1c", text="#dcf3e1", titlebar="#173d1e", titlebar_hover="#215229",
        accent="#2e8b57", accent_hover="#3fae70", accent_press="#25714a",
        btn_text="#ffffff", btn_text_soft="#ffffff",
        disabled_bg="#33473a", disabled_text="#89ac93",
        input_bg="#1f3624", border="#2f4d35",
    ),
}


class SegmentedButtonGroup(QWidget):
    currentTextChanged = Signal(str)

    def __init__(self, values, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons = {}
        for value in values:
            btn = QPushButton(value)
            btn.setObjectName("segBtn")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, v=value: self._on_click(v))
            layout.addWidget(btn)
            self._group.addButton(btn)
            self._buttons[value] = btn
        self._current = values[0]
        self._buttons[values[0]].setChecked(True)

    def _on_click(self, value):
        if self._current != value:
            self._current = value
            self.currentTextChanged.emit(value)

    def currentText(self):
        return self._current


class PhotoApp(QWidget):
    EXPANDED_WIDTH = 640

    def __init__(self):
        super().__init__()
        self.setWindowTitle(_WINDOW_TITLE_FOR_ACTIVATION)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowOpacity(1.0)
        self.resize(320, 40)
        self.is_mini = True
        self.is_adv_show = False
        self.current_theme = "Sáng"
        self.save_dir = "D:/ANHTHE"
        self.batch_src_dir = ""
        self._drag_offset = QPoint()
        self._is_closing = False
        self._running = False
        self._preview_full_rgb = None
        self._preview_lm = None
        self._mask_edit=None
        self._editing_mask=False
        self._want_editor=False
        self._preview_grabbing = False
        self._selected_source_paths = []
        self._manual_rot_override = False
        self.ui_signals = UiSignals()
        self.ui_signals.call.connect(self._dispatch_call)
        self.ui_signals.delayed_call.connect(self._dispatch_delayed_call)
        self._build_ui()
        self._move_to_top_right()
        self._clamp_to_screen()

        if LOCAL_MODE:
            self._init_local()
            return

        self._quick_source=0
        self._quick_history=None
        self._quick_busy=False
        self._quick_target=self._quick_ready=None
        self._quick_timer=QTimer(self)
        self._quick_timer.setSingleShot(True)
        self._quick_timer.timeout.connect(self._launch_quick)
        for signal in [self.chk_cut.toggled,self.bg_mode.currentTextChanged,self.hex_input.textChanged,
                       self.dpi_input.textChanged,*(opt.toggled for opt in self.ps_options.values())]:
            signal.connect(self._ps_controls_changed)
        self._proof_cache=None
        self._ps_id=0
        self._last_notice=None
        self._sync_timer=QTimer(self)
        self._sync_timer.timeout.connect(self._follow_ps)
        self._sync_timer.start(250)
        PhotoshopBridge.start_server(
            on_connection_changed=self._on_uxp_connection,
            on_trigger_run=lambda: self.after(0, self._on_f2_pressed),
        )
        self._on_uxp_connection(PhotoshopBridge.is_connected())
        self._start_ps_auto_launcher()
        self._start_ps_lifecycle_watcher()
        self._start_ps_f2_listener()

    def _start_ps_auto_launcher(self):
        def _launch():
            time.sleep(1.5)
            if _APP_CLOSING.is_set() or PhotoshopBridge.is_connected() or _is_photoshop_running():
                return
            exe = _find_photoshop_exe()
            if exe:
                try:
                    self.after(0, lambda: self.set_status("Đang tự khởi động Photoshop...", "blue"))
                    subprocess.Popen(
                        [exe],
                        close_fds=True,
                        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                    )
                except Exception as err:
                    _log_error("Tự mở Photoshop lỗi", err)

        threading.Thread(target=_launch, daemon=True).start()

    def _start_ps_lifecycle_watcher(self):
        def _watch():
            ps_seen = False
            while not _APP_CLOSING.is_set():
                if PhotoshopBridge.is_connected() or _is_photoshop_running():
                    ps_seen = True
                elif ps_seen:
                    time.sleep(1.2)
                    if not PhotoshopBridge.is_connected() and not _is_photoshop_running():
                        self.after(0, self.on_closing)
                        return
                time.sleep(0.6)

        threading.Thread(target=_watch, daemon=True).start()

    def _start_ps_f2_listener(self):
        def _loop():
            was_pressed = False
            while not _APP_CLOSING.is_set():
                try:
                    pressed = (win32api.GetAsyncKeyState(win32con.VK_F2) & 0x8000) != 0
                    if pressed and not was_pressed:
                        fg = win32gui.GetForegroundWindow()
                        title = win32gui.GetWindowText(fg).lower() if fg else ""
                        cls = win32gui.GetClassName(fg).lower() if fg else ""
                        is_ps = (
                            "adobe photoshop" in title
                            or cls in ("photoshop", "owl.applicationframe")
                            or title == "photo master"
                        )
                        if is_ps:
                            self.after(0, self._on_f2_pressed)
                    was_pressed = pressed
                except Exception:
                    pass
                time.sleep(0.05)

        threading.Thread(target=_loop, daemon=True).start()

    def _on_f2_pressed(self):
        if self._editing_mask: return
        if _APP_CLOSING.is_set():
            return
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        if not self._running:
            self.run_process()

    def _on_uxp_connection(self, connected):
        self.after(0,self.connection.setStyleSheet,"color:#0a8544" if connected else "color:#99520c")
        self.after(0,self.connection.setText,"●  Photoshop · Đã kết nối" if connected else "●  Chờ Photoshop")
        if _APP_CLOSING.is_set() or self._running:
            return
        if connected:
            self.after(0, lambda: self.set_status("Đã kết nối Photoshop (UXP) — Nhấn F2 để chạy", "green"))
            if not self._selected_source_paths:
                self.after(0, lambda: self.load_active_ps_preview(silent=True))
        else:
            self.after(0, lambda: self.set_status("Đang chờ plugin PhotoMaster Bridge...", "orange"))

    def _build_ui(self):
        studio_ui.build(self,LOCAL_MODE,SPEC_DEFAULT,THEMES,SegmentedButtonGroup)

    def choose_dest(self):
        path=QFileDialog.getExistingDirectory(self,"Chọn thư mục lưu",self.save_dir)
        if path:
            self.save_dir=path
            self.drive_combo.setText(path)

    def compare(self,active):
        self.canvas.compare=active
        self.canvas.update()

    def queue_history(self,*args):
        if not self.restoring:
            self.history_timer.start(300)

    def record(self):
        if self.restoring: return
        state=tuple(s.value() for s in self.sliders)+(self.chk_auto_level.isChecked(),self._manual_rot_override)
        if not self.history or self.history[-1]!=state:
            self.history.append(state)
            self.history=self.history[-60:]
            self.future.clear()
        self.undo_btn.setEnabled(len(self.history)>1)
        self.redo_btn.setEnabled(bool(self.future))

    def step(self,direction):
        self.record()
        if direction<0 and len(self.history)>1:
            self.future.append(self.history.pop())
        elif direction>0 and self.future:
            self.history.append(self.future.pop())
        else: return
        state=self.history[-1]
        self.restoring=True
        self.chk_auto_level.blockSignals(True)
        self.chk_auto_level.setChecked(state[-2])
        self.chk_auto_level.blockSignals(False)
        for ctrl,value in zip(self.sliders,state):
            ctrl.setValue(value)
        self._manual_rot_override=state[-1]
        self.restoring=False
        self.record()
        self._on_tune_preview_changed()

    def apply_style(self):
        self.setStyleSheet(studio_ui.style(THEMES[self.current_theme]))
        from PySide6.QtGui import QPainter,QColor,QIcon
        for b in self.findChildren(QPushButton):
            key=b.property("asset")
            if not key or key in ("app","export"): continue
            pic=studio_ui.icon(key).pixmap(36,36)
            if pic.isNull(): continue
            painter=QPainter(pic)
            painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
            painter.fillRect(pic.rect(),QColor(THEMES[self.current_theme]["text"]))
            painter.end()
            b.setIcon(QIcon(pic))

    def eventFilter(self, watched, event):
        if watched is self.title_bar:
            if event.type() == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
                self.cycle_display_state()
                return True
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return True
            if event.type() == QEvent.MouseMove and event.buttons() & Qt.LeftButton:
                self.move(event.globalPosition().toPoint() - self._drag_offset)
                return True
        return super().eventFilter(watched, event)

    def after(self, milliseconds, callback, *args):
        if _APP_CLOSING.is_set():
            return
        if milliseconds <= 0:
            self.ui_signals.call.emit(callback, args)
        else:
            self.ui_signals.delayed_call.emit(milliseconds, callback, args)

    def _dispatch_call(self, callback, args):
        if not _APP_CLOSING.is_set():
            callback(*args)

    def _dispatch_delayed_call(self, milliseconds, callback, args):
        if not _APP_CLOSING.is_set():
            QTimer.singleShot(milliseconds, lambda: callback(*args) if not _APP_CLOSING.is_set() else None)

    def set_status(self, text, color="gray"):
        colors = {
            "gray": "#aaaaaa",
            "blue": "#3498db",
            "purple": "#9b59b6",
            "green": "#2ecc71",
            "red": "#e74c3c",
            "orange": "#f39c12",
        }
        self.status.setText(text)
        self.status.setToolTip(text)
        if self.current_theme=="Sáng":
            colors.update(gray="#445267",green="#147044",orange="#904200",blue="#075aa5",red="#bc2020")
        self.status.setStyleSheet(f"color: {colors.get(color, color)};")
        QTimer.singleShot(0, self._refit_height)

    def _max_screen_height(self):
        screen = QApplication.primaryScreen()
        if screen is None:
            return 720
        return max(480, screen.availableGeometry().height() - 12)

    def _refit_height(self):
        if not self.isMaximized():
            self._clamp_to_screen()

    def _clamp_to_screen(self):
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = max(avail.left(), min(self.x(), avail.right() - self.width()))
        y = max(avail.top(), min(self.y(), avail.bottom() - self.height()))
        if x != self.x() or y != self.y():
            self.move(x, y)

    def _set_run_button(self, text, color, enabled):
        for ctrl in self.locked_controls:
            ctrl.setEnabled(not self._running)
        if not self._running:
            self.record()
        self.right.setEnabled(not self._running)
        self.left.setEnabled(not self._running)
        self.btn_pick_preview.setEnabled(not self._running)
        self.btn_grab_ps.setEnabled(not self._running)
        self.btn.setText(text)
        self.btn.setEnabled(enabled)
        self.btn.setStyleSheet(f"QPushButton#runButton {{ background: {color}; color: white; font-weight: bold; }}")
        self.btn_mini_run.setText(text if enabled else "⏳ ...")
        self.btn_mini_run.setEnabled(enabled)
        self.btn_mini_run.setStyleSheet(f"QPushButton#runButton {{ background: {color}; color: white; font-weight: bold; }}")
        self.combo_backup.setEnabled(enabled and not self._running)

    def _move_to_top_right(self, margin_x=150, margin_y=0):
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        self.move(available.right() - self.width() - margin_x, available.top() + margin_y)

    def cycle_display_state(self):
        self.toggle_mini_ui()

    def _sync_mini_button(self):
        self.btn_mini_run.setVisible(self.is_mini)

    def toggle_mini_ui(self):
        if self.isMaximized(): self.showNormal()
        if not self.is_mini: self.standard_size=self.size()
        self.is_mini=not self.is_mini
        self.is_adv_show=not self.is_mini
        for ctrl in [self.main_container,self.connection,*self.bar_controls]:
            ctrl.setVisible(not self.is_mini)
        self._sync_mini_button()
        self.btn_main_toggle.setText("" if self.is_mini else "Photo Master")
        self.layout().activate()
        if self.is_mini: self.resize(340,44)
        else: self.resize(self.standard_size)
        self._clamp_to_screen()

    def reset_button(self):
        self._running = False
        if not LOCAL_MODE:
            _CANCEL_RUN.clear()
            if self.preview_kind.text().endswith("Đang tách nền…"):
                QTimer.singleShot(0,self._resume_quick)
        self._sync_mini_button()
        self._set_run_button("Xuất ảnh   F2", "#d35400", True)

    def update_alpha(self, value):
        self.setWindowOpacity(float(value) / 100.0)

    def change_theme(self, theme_name):
        if theme_name in THEMES:
            self.current_theme = theme_name
            self.apply_style()

    def _compute_auto_rotation_deg(self, lm_data):
        tilt_deg = compute_eye_tilt_deg(lm_data)
        if abs(tilt_deg) < 0.25:
            return 0
        return int(np.clip(round(tilt_deg), -15, 15))

    def _apply_auto_rotation_if_enabled(self, force=False):
        if not force and (not self.chk_auto_level.isChecked() or self._manual_rot_override):
            return
        deg = self._compute_auto_rotation_deg(self._preview_lm)
        self.sld_rot_tune.blockSignals(True)
        self.sld_rot_tune.setValue(deg)
        self.sld_rot_tune.blockSignals(False)
        self.lbl_rot_val.setText(str(deg))

    def _on_auto_level_toggled(self, checked):
        if not checked and not self._manual_rot_override:
            self.sld_rot_tune.blockSignals(True)
            self.sld_rot_tune.setValue(0)
            self.sld_rot_tune.blockSignals(False)
            self.lbl_rot_val.setText("0")
            self._on_tune_preview_changed()
        if checked:
            self._manual_rot_override = False
            self._apply_auto_rotation_if_enabled(force=True)
            self._on_tune_preview_changed()

    def _on_manual_rot_changed(self, _value):
        self._manual_rot_override = True

    def _set_preview_source_frame(self, full_rgb):
        small_rgb = _downscale_preview_frame(full_rgb, max_side=640)
        lm_data = extract_preview_landmarks(small_rgb)
        self.after(0,self._accept_preview,small_rgb,lm_data)

    def _accept_preview(self,small_rgb,lm_data):
        if not LOCAL_MODE: self._cancel_quick(clear=True)
        self.canvas.adjust(0)
        self._preview_full_rgb = small_rgb
        self._preview_lm = lm_data
        self._manual_rot_override = False
        self._apply_auto_rotation_if_enabled(force=False)
        self.history.clear()
        self.record()
        self._on_tune_preview_changed()

    def _clear_ps_view(self):
        self._cancel_quick(clear=True)
        self._forget_mask()
        self._ps_id=0
        self._proof_cache=None
        self.ps_render.setText("Xem trước bằng Photoshop")
        self._selected_source_paths=[]
        self._preview_full_rgb=self._preview_lm=None
        self.canvas.current=self.canvas.original=None
        self.canvas.update()
        self.filename.setText("Chưa chọn ảnh")
        self.lbl_checklist.setText("Chờ ảnh từ Photoshop")

    def _follow_ps(self):
        if self._editing_mask or self._running or self._preview_grabbing or _stop_requested() or self.chk_batch.isChecked():
            return
        server=_UxpWsServer.get()
        if not server.is_connected():
            self._last_notice=None
            self._proof_cache=None
            if self._ps_id: self._clear_ps_view()
            return
        notice=server.active_notice
        if notice is None or notice is self._last_notice:
            return
        self._last_notice=notice
        doc_id,name=notice
        if not doc_id:
            self._clear_ps_view()
            self.set_status("Photoshop chưa mở ảnh · Chọn Mở ảnh","blue")
        elif doc_id!=self._ps_id:
            self.load_active_ps_preview(silent=True)
        elif not self._selected_source_paths:
            self.filename.setText(name)

    def load_active_ps_preview(self, silent=False, paths=None):
        if _APP_CLOSING.is_set() or self._running or self._preview_grabbing:
            return
        if not PhotoshopBridge.is_connected() and not paths:
            if not silent:
                self.set_status("Đang chờ kết nối PhotoMaster Bridge.","orange")
            return
        paths=list(paths or [])
        self._proof_cache=None
        self._cancel_quick()
        self._preview_grabbing=True
        self._notice_at_start=_UxpWsServer.get().active_notice
        self.btn_pick_preview.setEnabled(False)
        self.btn_grab_ps.setEnabled(False)
        self.set_status("Đang mở ảnh trong Photoshop…" if paths else "Đang lấy ảnh từ Photoshop…","blue")
        def worker():
            info=None
            dest=DATA_DIR / ("preview_"+uuid.uuid4().hex+".png")
            try:
                ps=PhotoshopBridge()
                info=ps.open_document(paths[0]) if paths else ps.active_info()
                if not info["count"]:
                    self.after(0,self._finish_ps_view,info,None,[],"")
                    return
                frame=ps.snapshot(dest,info["id"])
                small=_downscale_preview_frame(frame)
                landmarks=extract_preview_landmarks(small)
                check=ps.active_info()
                if check["id"]!=info["id"] or check["name"]!=info["name"] or info.get("history")!=check.get("history"):
                    self.after(0,self._finish_ps_view,check,None,[],"changed")
                    return
                self.after(0,self._finish_ps_view,info,(small,landmarks),paths,"")
            except Exception as exc:
                _log_error("Đồng bộ tài liệu Photoshop",exc)
                self.after(0,self._finish_ps_view,info,None,paths,str(exc))
            finally:
                try: dest.unlink(missing_ok=True)
                except OSError: pass
        threading.Thread(target=worker,daemon=True).start()

    def _finish_ps_view(self,info,payload,paths,error):
        self._preview_grabbing=False
        self.btn_pick_preview.setEnabled(True)
        self.btn_grab_ps.setEnabled(True)
        if not payload:
            self._last_notice=getattr(self,"_notice_at_start",None)
            if info and info.get("id") and error!="changed":
                if self._ps_id!=info["id"]:
                    self._forget_mask()
                self._cancel_quick(clear=True)
                self._ps_id=info["id"]
                self._selected_source_paths=paths if len(paths)>1 else []
                self.filename.setText(info["name"])
                self._preview_full_rgb=self._preview_lm=None
                self.canvas.current=self.canvas.original=None
                self.canvas.update()
                self.lbl_checklist.setText("Chưa có bản xem trước")
                self.set_status("Đã mở trong PS · Lỗi xem trước: "+error,"orange")
                return
            if error and error!="changed" and self._ps_id:
                self.set_status("Không mở được tệp · "+error,"red")
                return
            self._clear_ps_view()
            if error=="changed":
                QTimer.singleShot(160,lambda:self.load_active_ps_preview(True))
            else:
                self.set_status(error or "Photoshop chưa mở ảnh · Chọn Mở ảnh","red" if error else "blue")
            return
        self._last_notice=getattr(self,"_notice_at_start",None)
        if self._ps_id!=info["id"] or (self._mask_edit and self._mask_edit[0][1]!=info.get("history")):
            self._forget_mask()
        self._ps_id=info["id"]
        self._selected_source_paths=paths if len(paths)>1 else []
        self._quick_history=info.get("history")
        self._accept_preview(*payload)
        self.filename.setText(info["name"] + (f" · 1/{len(paths)}" if len(paths)>1 else ""))
        self.set_status("Đã lấy từ Photoshop · "+info["name"],"green")

    def _pick_preview_images(self):
        if self._editing_mask or self._running or self._preview_grabbing: return
        if not PhotoshopBridge.is_connected():
            self.set_status("Kết nối PhotoMaster Bridge 2.1 trước khi mở ảnh.","orange")
            return
        paths,_=QFileDialog.getOpenFileNames(self,"Mở trong Photoshop","","Ảnh (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.psd)")
        if paths:
            self.chk_batch.setChecked(False)
            self.load_active_ps_preview(paths=[str(Path(p).resolve()) for p in paths])

    def _reset_tune_sliders(self):
        spec = self._get_base_preset_spec()
        init_dist = int(round(spec["dist"] * 100))
        init_y = int(round(spec["y"] * 100))
        self._manual_rot_override = False
        init_rot = self._compute_auto_rotation_deg(self._preview_lm) if self.chk_auto_level.isChecked() else 0

        updates = (
            (self.sld_dist, self.lbl_dist_val, init_dist),
            (self.sld_y, self.lbl_y_val, init_y),
            (self.sld_move_x, self.lbl_move_x_val, 0),
            (self.sld_rot_tune, self.lbl_rot_val, init_rot),
            (self.sld_bright_tune, self.lbl_bright_val, 0),
            (self.sld_contrast_tune, self.lbl_contrast_val, 0),
        )
        for sld, lbl, val in updates:
            sld.blockSignals(True)
            sld.setValue(val)
            sld.blockSignals(False)
            lbl.setText(str(val))
        self.record()
        self._on_tune_preview_changed()

    def _get_base_preset_spec(self, choice_text=None, dpi_val=None):
        choice = (choice_text if choice_text is not None else self.combo.currentText()).strip()
        if dpi_val is None:
            try:
                dpi_val = int(self.dpi_input.text())
            except ValueError:
                dpi_val = 300

        # 1. Ưu tiên tra cứu Preset có sẵn trong SPEC_DEFAULT trước (để "13x18" nhận đúng 20% / 67%)
        for k, v in SPEC_DEFAULT.items():
            if k.strip() == choice:
                return dict(v)

        # 2. Chỉ parse kích thước tự nhập (ví dụ "3x4", "5x7") nếu không trùng Preset nào
        parsed = try_parse_size(choice, dpi_val)
        if parsed:
            return {
                "w": parsed["w"],
                "h": parsed["h"],
                "dist": 0.25,
                "y": 0.60,
                "h_mm": parsed["h_mm"],
                "strict": False,
                "head_min": parsed["head_min"],
                "head_max": parsed["head_max"],
            }

        return dict(SPEC_DEFAULT["13x18"])

    def _compute_final_crop_params(self, ui_data=None):
        if ui_data is not None:
            choice = ui_data["choice"]
            dpi = ui_data["target_dpi"]
            final_dist_pc = max(0.05, ui_data["sld_dist"] / 100.0)
            final_eye_y_pc = float(np.clip(1.0 - (ui_data["sld_y"] / 100.0), 0.05, 0.95))
            dx_norm = ui_data.get("move_x", 0) / 100.0
            rot_deg = ui_data.get("rot_tune", 0)
            bright = ui_data.get("bright_tune", 0)
            contrast = ui_data.get("contrast_tune", 0)
        else:
            choice = self.combo.currentText()
            try:
                dpi = int(self.dpi_input.text())
            except ValueError:
                dpi = 300
            final_dist_pc = max(0.05, self.sld_dist.value() / 100.0)
            final_eye_y_pc = float(np.clip(1.0 - (self.sld_y.value() / 100.0), 0.05, 0.95))
            dx_norm = self.sld_move_x.value() / 100.0
            rot_deg = self.sld_rot_tune.value()
            bright = self.sld_bright_tune.value()
            contrast = self.sld_contrast_tune.value()

        spec = self._get_base_preset_spec(choice_text=choice, dpi_val=dpi)
        return {
            "spec": spec,
            "final_dist_pc": final_dist_pc,
            "final_eye_y_pc": final_eye_y_pc,
            "final_dx_norm": dx_norm,
            "final_rot_deg": rot_deg,
            "final_bright": bright,
            "final_contrast": contrast,
        }

    def _resume_quick(self):
        if (not self._running and not self._preview_grabbing and not self._editing_mask
                and self.preview_kind.text().endswith("Đang tách nền…")):
            self._on_tune_preview_changed()

    def _cancel_quick(self, clear=False):
        self._quick_target=None
        self._quick_timer.stop()
        if clear:
            self._quick_ready=None
            self._quick_source+=1
            self.preview_kind.clear()

    def _quick_composite(self,source,crop,p):
        """Reuse one source-space matte across all geometry and colour changes."""
        self.preview_kind.setToolTip("")
        self.preview_kind.setText("Xem nhanh · Nền gốc")
        if not self.chk_cut.isChecked() or not self._ps_id:
            self._cancel_quick()
            return crop
        try:
            color=LocalPhotoApp._color({"chk_cut":True,"bg_mode":self.bg_mode.currentText(),
                                       "hex_input":self.hex_input.text()})
        except ValueError:
            self._cancel_quick()
            self.preview_kind.setText("Xem nhanh · Kiểm tra mã màu nền")
            return crop
        refine=self.ps_options["refine"].isChecked() and self.ps_options["srgb"].isChecked()
        mat=None
        matte_id=0
        label="MediaPipe"
        if self._mask_edit:
            identity,mat=self._mask_edit
            if identity!=(self._ps_id,self._quick_history):
                self._cancel_quick()
                self.preview_kind.setText("Ảnh đã đổi · Nhấn Lấy từ PS")
                return crop
            matte_id=id(mat)
            label="Vùng đã sửa"
        elif self._proof_cache:
            cache_key,proof=self._proof_cache
            if (cache_key==(self._ps_id,True,self.ps_options["refine"].isChecked(),self.ps_options["srgb"].isChecked())
                    and proof["state"]==self._quick_history and proof["mask"]):
                mat=np.frombuffer(proof["mask"],np.uint8).reshape(proof["size"][::-1])
                matte_id=id(proof["mask"])
                label="Mặt nạ từ bản PS"
        # Hold a strong reference while cached to prevent identity reuse between edits.
        token=(self._quick_source,self._ps_id,refine,label,matte_id)
        if self._quick_ready and self._quick_ready[0]==token:
            self._cancel_quick()
            _,alpha,_,error=self._quick_ready
            if error:
                self.preview_kind.setText("Chưa tách được · Thử xem bằng PS")
                self.preview_kind.setToolTip(error)
                return crop
            self.preview_kind.setToolTip("")
            self.preview_kind.setText("Xem nhanh · "+label)
            alpha=transform_frame(alpha,source.size,self._preview_lm,p,0)
            return Image.composite(crop,Image.new("RGB",crop.size,color),alpha)
        self.preview_kind.setText("Xem nhanh · Đang tách nền…")
        if not self._quick_target or self._quick_target[0]!=token:
            self._quick_target=(token,source,mat)
            if not self._quick_busy:
                self._quick_timer.start(45)
        return crop

    def _launch_quick(self):
        if self._quick_busy or not self._quick_target or self._running or self._preview_grabbing:
            return
        job=self._quick_target
        token,source,mat=job
        self._quick_busy=True
        def stopped():
            return self._quick_target is not job or _stop_requested() or self._is_closing
        def worker():
            alpha=None
            error=""
            try:
                if mat is not None:
                    alpha=Image.fromarray(cv2.resize(mat,source.size,interpolation=cv2.INTER_AREA))
                else:
                    import portrait_mask
                    alpha=portrait_mask.estimate(source,_quick_segment,_guided_filter_gray,stopped,0,token[2])
            except InterruptedError:
                pass
            except Exception as exc:
                error=str(exc) or type(exc).__name__
            finally:
                self.after(0,self._finish_quick,job,alpha,error)
        threading.Thread(target=worker,daemon=True).start()

    def _finish_quick(self,job,alpha,error):
        self._quick_busy=False
        if self._is_closing or self._running or self._preview_grabbing or self._editing_mask:
            return
        if self._quick_target is not job:
            if self._quick_target:
                self._quick_timer.start(1)
            return
        self._quick_target=None
        if alpha is None and not error:
            return
        self._quick_ready=(job[0],alpha,job[2],error)
        self._on_tune_preview_changed()

    def _on_tune_preview_changed(self):
        if self._preview_full_rgb is None or _APP_CLOSING.is_set():
            return
        if self.restoring: return
        if not LOCAL_MODE:
            if self.ps_render.text().startswith("Đang xem"):
                self.set_status("Xem nhanh · Nhấn Xem trước bằng Photoshop để kiểm tra trước khi xuất.","blue")
            self.ps_render.setText("Xem trước bằng Photoshop")
        p = self._compute_final_crop_params()
        info = render_crop_box_preview(
            self._preview_full_rgb,
            self._preview_lm,
            spec=p["spec"],
            final_dist_pc=p["final_dist_pc"],
            final_eye_y_pc=p["final_eye_y_pc"],
            dx_norm=p["final_dx_norm"],
            rot_deg=p["final_rot_deg"] if LOCAL_MODE else -p["final_rot_deg"],
            bright_delta=p["final_bright"],
            contrast_delta=p["final_contrast"],
        )
        self._render_biometrics_ui(info)

    def _render_biometrics_ui(self, info):
        def pix(rgb):
            h,w,_=rgb.shape
            return QPixmap.fromImage(QImage(rgb.data,w,h,3*w,QImage.Format_RGB888).copy())
        rgb=self._preview_full_rgb
        self.canvas.original=pix(rgb)
        self.canvas.current=self.canvas.original
        p=self._compute_final_crop_params()
        spec=p["spec"]
        c=info["checks"]
        valid=0<spec["w"]<=16000 and 0<spec["h"]<=16000
        if valid and c["single_face"]:
            factor=min(1,640/max(spec["w"],spec["h"]))
            p["spec"]={"w":max(1,round(spec["w"]*factor)),"h":max(1,round(spec["h"]*factor))}
            source=Image.fromarray(rgb)
            try:
                if not LOCAL_MODE:
                    # The PS transform negates the UI angle. Match it in the PIL preview.
                    p["final_rot_deg"]=-p["final_rot_deg"]
                crop=render(source,source.size,self._preview_lm,p,(255,255,255))
                if not LOCAL_MODE:
                    crop=self._quick_composite(source,crop,p)
                self.canvas.current=pix(np.array(crop))
            except ValueError:
                valid=False
        if not LOCAL_MODE and not (valid and c["single_face"]):
            self._cancel_quick()
            self.preview_kind.setText("Xem nhanh · Kiểm tra khuôn mặt và khung")
        self.canvas.update()
        ok=valid and all(c.values())
        checks=["Một khuôn mặt","Cỡ đầu","Trong khung","Góc xoay","Lệch tâm","Độ sáng","Độ nét"]
        failed=[label for label,v in zip(checks,c.values()) if not v]
        summary="✓  Một khuôn mặt     ✓  Đúng khung" if ok else "Kiểm tra: "+(", ".join(failed) or "kích thước")
        self.lbl_checklist.setText(summary)
        self.lbl_checklist.setStyleSheet("padding:8px;border-radius:6px;color:#166444;background:#dcf9ec" if ok else "padding:8px;border-radius:6px;color:#854500;background:#fff1d3")
        self.lbl_checklist.setToolTip(f"Đầu {info['head_mm']} mm · Nghiêng {info['tilt_deg']}° · Lệch {info['offset_mm']} mm · Sáng {info['brightness']} · Nét {info['sharpness']}")

    def _perform_shutdown(self):
        if self._is_closing:
            return
        self._is_closing = True
        self.hide()

        def _shutdown_sequence():
            release_all_resources()
            os._exit(0)

        threading.Thread(target=_shutdown_sequence, daemon=True).start()
        watchdog = threading.Timer(1.2, lambda: os._exit(0))
        watchdog.daemon = True
        watchdog.start()

    def on_closing(self):
        self._perform_shutdown()
        self.close()
        QApplication.quit()

    def closeEvent(self, event):
        self._perform_shutdown()
        event.accept()

    def sync_preset(self, choice):
        spec = self._get_base_preset_spec(choice_text=choice)
        init_dist = int(round(spec["dist"] * 100))
        init_y = int(round(spec["y"] * 100))

        self.sld_dist.blockSignals(True)
        self.sld_y.blockSignals(True)
        self.sld_dist.setValue(init_dist)
        self.sld_y.setValue(init_y)
        self.sld_dist.blockSignals(False)
        self.sld_y.blockSignals(False)
        self.lbl_dist_val.setText(str(init_dist))
        self.lbl_y_val.setText(str(init_y))
        self.history.clear()
        self.record()
        self._on_tune_preview_changed()

    def toggle_bg_mode(self, choice):
        self.frame_hex.setVisible(choice == "Tùy chỉnh")

    def toggle_batch_mode(self):
        checked = self.chk_batch.isChecked()
        self.btn_select_batch_dir.setEnabled(checked)
        self.chk_reopen.setEnabled(not checked)
        if checked:
            self._prior_reopen = self.chk_reopen.isChecked()
            self.chk_reopen.setChecked(False)
        else:
            self.chk_reopen.setChecked(getattr(self,"_prior_reopen",True))

    def select_batch_src_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa danh sách ảnh gốc cần xử lý")
        if folder:
            self.batch_src_dir = folder
            self.set_status(f"Đã chọn nguồn: ...{folder[-15:]}", "blue")

    def reopen_backup_file(self, index):
        if self._running or not self.btn.isEnabled() or _stop_requested():
            return
        target_path = self.combo_backup.itemData(index)
        if not target_path:
            return
        if not os.path.exists(target_path):
            QMessageBox.critical(self, "Lỗi", "Bản sao ảnh gốc tạm thời không còn tồn tại.")
            return
        self.set_status("Đang nạp lại ảnh gốc...", "blue")

        self.load_active_ps_preview(paths=[target_path])

    def update_backup_ui(self, display_name, backup_path):
        existing = {self.combo_backup.itemText(i) for i in range(self.combo_backup.count())}
        label, n = display_name, 2
        while label in existing:
            label = f"{display_name} ({n})"
            n += 1
        self.combo_backup.addItem(label, str(backup_path))
        self.combo_backup.setCurrentIndex(self.combo_backup.count() - 1)

    def _request_stop(self):
        _CANCEL_RUN.set()
        PhotoshopBridge.abort_current()
        self.set_status("Đang hủy thao tác UXP và trả quyền lại cho Photoshop...", "orange")
        self._set_run_button("⏳ ĐANG DỪNG", "#7f8c8d", False)


    def _finish_stop(self):
        _CANCEL_RUN.clear()
        self.reset_button()
        self.set_status("Đã dừng và trả lại quyền điều khiển cho Photoshop.", "gray")

    def _read_controls(self):
        return {
                **({} if LOCAL_MODE else {k:v.isChecked() for k,v in self.ps_options.items()}),
                "batch_dir": self.batch_src_dir,
                "choice": self.combo.currentText(),
                "target_dpi": int(self.dpi_input.text()),
                "sld_y": self.sld_y.value(),
                "sld_dist": self.sld_dist.value(),
                "chk_cut": self.chk_cut.isChecked(),
                "bg_mode": self.bg_mode.currentText(),
                "hex_input": self.hex_input.text(),
                "save_dir": self.save_dir,
                "chk_reopen": self.chk_reopen.isChecked(),
                "move_x": self.sld_move_x.value(),
                "rot_tune": self.sld_rot_tune.value(),
                "bright_tune": self.sld_bright_tune.value(),
                "contrast_tune": self.sld_contrast_tune.value(),
                "selected_source_paths": list(self._selected_source_paths),
                "auto_level": self.chk_auto_level.isChecked(),
                "manual_rot_override": self._manual_rot_override,
            }

    def run_process(self):
        if self._editing_mask: return
        if _APP_CLOSING.is_set():
            return
        if self._running:
            self._request_stop()
            return
        if not LOCAL_MODE and not PhotoshopBridge.is_connected():
            self.set_status("Mở PhotoMaster Bridge 2.1.0 trong Photoshop trước khi xuất.","orange")
            return
        if self._preview_grabbing:
            self.set_status("Đang lấy ảnh từ Photoshop, vui lòng chờ.","orange")
            return
        try:
            ui_data=self._read_controls()
        except ValueError:
            QMessageBox.critical(self, "Lỗi dữ liệu", "Độ phân giải DPI mục tiêu phải là dạng số nguyên.")
            return

        if LOCAL_MODE:
            return self._local_start(ui_data)

        self._cancel_quick()
        ui_data["expected_id"]=None if self.chk_batch.isChecked() else self._ps_id
        self._running = True
        _CANCEL_RUN.clear()
        self._sync_mini_button()
        self._set_run_button("⏹ DỪNG", "#c0392b", True)
        if self.chk_batch.isChecked():
            if not self.batch_src_dir or not os.path.exists(self.batch_src_dir):
                QMessageBox.critical(self, "Lỗi thư mục", "Vui lòng chọn thư mục chứa danh sách ảnh gốc.")
                self.reset_button()
                return
            self.set_status("Khởi động chế độ hàng loạt...", "purple")
            threading.Thread(target=self._bg_batch_worker, args=(ui_data,), daemon=True).start()
        else:
            self.set_status("Đang kết nối Photoshop (UXP)...", "blue")
            threading.Thread(target=self._bg_worker, args=(ui_data,), daemon=True).start()

    def _edit_mask(self):
        if self._running or self._preview_grabbing or self._editing_mask:
            return
        if self.chk_batch.isChecked():
            self.set_status("Hãy mở riêng ảnh cần sửa trước khi chạy theo thư mục.","orange")
            return
        if not self.chk_cut.isChecked():
            self.chk_cut.setChecked(True)
        if not LOCAL_MODE:
            if not self._ps_id:
                self._pick_preview_images()
                return
            self._ps_preview(edit=True)
            return
        if not self._selected_source_paths:
            self._pick_preview_images()
            return
        self._want_editor=True
        self._schedule_preview()

    def _open_editor(self,key,rgb,alpha,color):
        from mask_editor import MaskEditor
        if self._is_closing or self._running: return
        old=self._mask_edit
        edited=old[1] if old and old[0]==key else None
        self._editing_mask=True
        try:
            dlg=MaskEditor(self,rgb,alpha,color,edited)
            if not dlg.exec(): return
            if not dlg.canvas.a.any():
                self.set_status("Vùng giữ lại trống. Chưa áp dụng thay đổi.","orange")
                return
            self._mask_edit=None if np.array_equal(dlg.canvas.a,dlg.canvas.base) else (key,dlg.canvas.a.copy())
            self.edit_mask_btn.setText("Sửa vùng chọn ✓" if self._mask_edit else "Sửa vùng chọn")
        finally:
            self._editing_mask=False
            if not LOCAL_MODE: QTimer.singleShot(0,self._resume_quick)
            if 'dlg' in locals(): dlg.deleteLater()
        if LOCAL_MODE:
            self._schedule_preview()
        else:
            self._ps_preview()

    def _forget_mask(self):
        self._mask_edit=None
        self._want_editor=False
        self.edit_mask_btn.setText("Sửa vùng chọn")

    def _ps_editor_ready(self,key,rgb,mask,color):
        self.reset_button()
        if self._ps_id==key[0]:
            self._open_editor(key,rgb,mask,color)

    def _ps_preview(self,edit=False):
        if self._running or self._preview_grabbing:
            return
        if not self._ps_id:
            self.load_active_ps_preview()
            return
        try:
            data = self._read_controls()
        except ValueError:
            self.set_status("Kiểm tra lại DPI.","orange")
            return
        self._cancel_quick()
        data.update(edit_mask=edit,preview=True, expected_id=self._ps_id)
        self._running=True
        _CANCEL_RUN.clear()
        self._set_run_button("DỪNG XEM TRƯỚC","#c0392b",True)
        self.set_status("Photoshop đang dựng bản xem trước…","blue")
        threading.Thread(target=self._bg_worker,args=(data,),daemon=True).start()

    def _show_ps_render(self,data,image,engine):
        self.reset_button()
        try:
            current = self._read_controls()
        except ValueError:
            return
        notice=_UxpWsServer.get().active_notice
        if (any(data.get(k)!=v for k,v in current.items()) or data["expected_id"]!=self._ps_id
                or (notice and notice[0]!=self._ps_id)):
            self.set_status("Ảnh hoặc thông số đã đổi. Nhấn xem trước lại.","orange")
            return
        self._cancel_quick()
        self.preview_kind.setToolTip("")
        self.preview_kind.setText("Photoshop · "+engine)
        self.canvas.current=QPixmap.fromImage(image)
        self.canvas.update()
        self.ps_render.setText("Đang xem bản PS · Dựng lại")
        self.set_status("Xem trước Photoshop · "+engine,"green")

    def _ps_controls_changed(self,*_):
        if self._preview_full_rgb is not None and not self._running:
            self._on_tune_preview_changed()

    def _run_photo_pipeline(self,ps,data,source=None,multi=False):
        from ps_edges import prepare
        preview=data.get("preview",False)
        spec=self._compute_final_crop_params(data)["spec"]
        w,h=spec["w"],spec["h"]
        if min(w,h)<20 or max(w,h)>16000 or w*h>24000000 or not 1<=data["target_dpi"]<=2400:
            raise ValueError("Kiểm tra kích thước khung (tối đa 24 MP, 20–16.000 px/cạnh) và DPI (1–2400).")
        if data["choice"].strip() not in {k.strip() for k in SPEC_DEFAULT} and not try_parse_size(data["choice"],data["target_dpi"]):
            raise ValueError("Loại ảnh không hợp lệ.")
        color=LocalPhotoApp._color(data)
        job=uuid.uuid4().hex
        backup=DATA_DIR/(job+"_source.png")
        retain=False
        try:
            # Reuse the exact matte for a new background or export, until PS history changes.
            key=(data.get("expected_id"),data["chk_cut"],data["refine"],data["srgb"])
            cache=self._proof_cache
            if cache and not multi and cache[0]==key and data.get("history")==cache[1]["state"]:
                cached=cache[1]
            else:
                cached=None
                self._proof_cache=None
            with tempfile.TemporaryDirectory(dir=DATA_DIR) as tmp:
                mask=Path(tmp)/"selection.raw"
                correction=Path(tmp)/"spill.rgb"
                proof=Path(tmp)/"preview.png"
                source=Path(source).resolve() if source else None
                stamp=source.stat() if source else None
                cfg=dict(expectedId=None if source else data["expected_id"],batchSource=str(source) if source else "",
                         maskPath=str(mask) if data["chk_cut"] else "",srgb=data["srgb"])
                if cached:
                    meta=cached
                    lm,eyes,engine=cached["lm"],cached["eyes"],cached["engine"]
                    source_w,source_h=cached["size"]
                    backup.write_bytes(cached["png"])
                    if cached["mask"]:
                        mask.write_bytes(cached["mask"])
                    if cached["spill"]:
                        correction.write_bytes(cached["spill"])
                else:
                    raw=ps.run_pipeline("prepare_"+job,["BACKUP"],dict(cfg,backupPath=str(backup)),timeout=150)
                    meta=json.loads(raw)
                    with Image.open(backup) as im:
                        frame=np.array(im.convert("RGB"))
                    small=_downscale_preview_frame(frame)
                    lm=extract_preview_landmarks(small)
                    if not lm or lm["face_count"]!=1:
                        raise ValueError("Cần đúng một khuôn mặt để căn khung.")
                    sh,sw=small.shape[:2]
                    eyes=[(lm[k+"x"]/sw,lm[k+"y"]/sh) for k in ("l","r")]
                    if math.dist(*[(x*sw,y*sh) for x,y in eyes])<8:
                        raise ValueError("Khoảng cách hai mắt quá nhỏ.")
                    engine="Giữ nền gốc"
                    if data["chk_cut"]:
                        native=prepare(frame,eyes,mask,correction,meta.get("selection"),data["refine"] and data["srgb"],
                                       LocalPhotoApp._probability,_guided_filter_gray,_stop_requested)
                        engine="Select Subject" if native else "MediaPipe dự phòng"
                        if not native:
                            _log_error("Select Subject","Vùng chọn thiếu hoặc không hợp lệ, dùng MediaPipe")
                    source_h,source_w=frame.shape[:2]
                    del frame
                    if preview:
                        assets=[backup,mask,correction]
                        if sum(f.stat().st_size for f in assets if f.exists())<=96*1024**2:
                            self._proof_cache=(key,dict(state=meta["state"],lm=lm,eyes=eyes,engine=engine,
                                size=(source_w,source_h),png=backup.read_bytes(),
                                mask=mask.read_bytes() if mask.exists() else None,
                                spill=correction.read_bytes() if correction.exists() else None))
                if _stop_requested():
                    raise InterruptedError()
                if source and (source.stat().st_mtime_ns!=stamp.st_mtime_ns or source.stat().st_size!=stamp.st_size):
                    raise ValueError("Tệp nguồn đã thay đổi khi xử lý.")
                if data["chk_cut"] and not source:
                    identity=(data["expected_id"],meta["state"])
                    if data.get("edit_mask"):
                        with Image.open(backup) as original:
                            rgb=np.asarray(original.convert("RGB"))
                        alpha=np.frombuffer(mask.read_bytes(),np.uint8).reshape(source_h,source_w)
                        self.after(0,self._ps_editor_ready,identity,rgb,alpha,color)
                        return engine
                    if self._mask_edit:
                        saved_key,edited=self._mask_edit
                        if saved_key!=identity or edited.shape!=(source_h,source_w):
                            raise ValueError("Ảnh PS đã đổi. Nhấn Lấy từ PS rồi sửa lại vùng chọn.")
                        mask.write_bytes(memoryview(edited))
                        engine+=" · Đã sửa tay"
                rotation=data["rot_tune"]
                if data["auto_level"] and not data["manual_rot_override"]:
                    rotation=self._compute_auto_rotation_deg(lm)
                cfg.update(engine=engine,state=meta["state"],sourceW=source_w,sourceH=source_h,
                    correction=str(correction) if correction.exists() else "",
                    leftEyeX=eyes[0][0],leftEyeY=eyes[0][1],rightEyeX=eyes[1][0],rightEyeY=eyes[1][1],
                    spec=dict(w=w,h=h),dpi=data["target_dpi"],eyeDist_pc=max(.05,data["sld_dist"]/100),
                    eyeY_pc=max(.05,min(.95,1-data["sld_y"]/100)),shift=data["move_x"]/100,
                    rotation=rotation,bright=data["bright_tune"],contrast=data["contrast_tune"],
                    bgType=1,hexColor=bytes(color).hex(),caf=data["caf"] and not data["chk_cut"],
                    sharp=data["sharp"],psd=data["psd"],previewPath=str(proof) if preview else "",
                    reopen=not multi and data["chk_reopen"],keep=not multi and not data["chk_reopen"],
                    folder=str(Path(data["save_dir"]).resolve()/time.strftime("%Y")/time.strftime("thang %m")),
                    base=time.strftime("%d-%Hh%Mm%S")+"_PM_"+job[:12])
                result=ps.run_pipeline("render_"+job,["PORTRAIT"],cfg,timeout=180)
                if preview:
                    with Image.open(proof) as im:
                        im.thumbnail((1800,1800),Image.Resampling.LANCZOS)
                        rgb=im.convert("RGB")
                        image=QImage(rgb.tobytes(),rgb.width,rgb.height,3*rgb.width,QImage.Format_RGB888).copy()
                    self.after(0,self._show_ps_render,data,image,engine)
                else:
                    if not multi:
                        retain=True
                        self.after(0,self.update_backup_ui,data["source_name"],str(backup))
                    if not result:
                        raise RuntimeError("Photoshop không trả về đường dẫn JPEG.")
                return engine
        finally:
            if not preview:
                self._proof_cache=None
            if not retain:
                backup.unlink(missing_ok=True)

    def _bg_batch_worker(self,data):
        self._bg_worker(dict(data,batch=True))

    def _bg_worker(self,data):
        try:
            ps=PhotoshopBridge()
            info=ps.active_info()
            batch=data.get("batch",False)
            if not batch:
                if not info["count"]:
                    self.after(0,self.reset_button)
                    self.after(0,self._pick_preview_images)
                    return
                if info["id"]!=data.get("expected_id"):
                    self.after(0,self.reset_button)
                    self.after(0,self.load_active_ps_preview)
                    return
            data["source_name"]=info["name"]
            data["history"]=info.get("history")
            if data.get("preview"):
                self._run_photo_pipeline(ps,data)
                return
            if batch:
                files=sorted(f for f in Path(data["batch_dir"]).iterdir() if f.is_file() and
                    f.suffix.lower() in (".jpg",".jpeg",".png",".tif",".tiff") and "_PM_" not in f.stem)
            else:
                files=[None]+list(data.get("selected_source_paths",[]))[1:]
            multi=batch or len(files)>1
            if not files:
                raise ValueError("Thư mục không có ảnh phù hợp.")
            success=fallback=0
            for idx,source in enumerate(files,1):
                if _stop_requested():
                    raise InterruptedError()
                self.after(0,self.set_status,f"Photoshop đang xử lý {idx}/{len(files)}…","blue")
                try:
                    engine=self._run_photo_pipeline(ps,data,source,multi)
                    fallback+=int(engine.startswith("MediaPipe"))
                    success+=1
                except (InterruptedError,TimeoutError,ConnectionError):
                    raise
                except Exception as exc:
                    if not multi:
                        raise
                    _log_error(f"Bỏ qua {source or info['name']}",exc)
            text=f"Đã xuất {success}/{len(files)}"
            if fallback:
                text+=f" · MediaPipe dự phòng {fallback} ảnh"
            if success<len(files):
                text+=" · Xem chinh_anh_ps_error.log"
            self.after(0,self.reset_button)
            self.after(0,self.set_status,text,"green" if success==len(files) else "orange")
        except InterruptedError:
            if not _stop_requested():
                self.after(0,self._finish_stop)
        except Exception as exc:
            _show_worker_error(self,"Lỗi Photoshop",exc)
        finally:
            if _CANCEL_RUN.is_set() and not _APP_CLOSING.is_set():
                self.after(0,self._finish_stop)


class LocalPhotoApp(PhotoApp):
    def _init_local(self):
        from PySide6.QtGui import QShortcut, QKeySequence
        self.shortcut = QShortcut(QKeySequence("F2"), self)
        self.shortcut.activated.connect(self._on_f2_pressed)
        self.save_dir = str(Path.home() / "Pictures" / "PhotoMaster")
        self.drive_combo.setText(self.save_dir)
        self.set_status("Độc lập · Kéo để căn ảnh, lăn chuột để đổi tỉ lệ mặt.", "blue")

        self._generation=0
        self._busy_preview=False
        self._queued_preview=False
        self._cache=None
        self._render_lock=threading.Lock()
        self._preview_timer=QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._launch_preview)
        for sig in (self.chk_cut.toggled,self.bg_mode.currentTextChanged,self.hex_input.textChanged,
                    self.cut_engine.currentIndexChanged,self.studio_edges.toggled):
            sig.connect(self._schedule_preview)
        self.dpi_input.textChanged.connect(self._schedule_preview)

    def _schedule_preview(self,*_):
        if not hasattr(self,"_preview_timer"): return
        self._generation+=1
        self._queued_preview=False
        self._preview_timer.stop()
        if not self._selected_source_paths or self._running or self._is_closing: return
        if not self.chk_cut.isChecked():
            self._want_editor=False
            self._show_plain()
            self.set_status("Ảnh gốc · Đã tắt tách nền","gray")
            return
        self.set_status("Đang cập nhật nền ảnh đầu tiên…","blue")
        self._preview_timer.start(180)

    def _show_plain(self):
        if self._preview_full_rgb is not None:
            super()._on_tune_preview_changed()

    def _on_tune_preview_changed(self,*_):
        if self.restoring: return
        self._show_plain()
        self._schedule_preview()

    @staticmethod
    def _color(data):
        if not data["chk_cut"] or data["bg_mode"]=="Trắng": return (255,255,255)
        if data["bg_mode"]=="Xanh": return (39,114,208)
        code=data["hex_input"].strip().lstrip("#")
        if len(code)!=6 or any(c not in "0123456789abcdefABCDEF" for c in code):
            raise ValueError("Mã màu cần 6 ký tự HEX.")
        return tuple(bytes.fromhex(code))

    def _launch_preview(self):
        if self._running or self._is_closing or not self._selected_source_paths: return
        if self._busy_preview:
            self._queued_preview=True
            return
        gen=self._generation
        path=self._selected_source_paths[0]
        try:
            data=self._read_controls()
            data.update(cut_engine=self.cut_engine.currentIndex(),studio=self.studio_edges.isChecked())
            color=self._color(data)
        except ValueError as e:
            self._want_editor=False
            self._show_plain()
            self.set_status(f"Chưa thay nền · {e}","orange")
            return
        self._busy_preview=True
        def work():
            result=None
            error=""
            try:
                out,_=self._render_local(path,data,color,
                    lambda:self._generation!=gen or self._is_closing or _stop_requested())
                out.thumbnail((1200,1200),Image.Resampling.LANCZOS)
                result=np.array(out)
            except InterruptedError:
                pass
            except Exception as exc:
                error=str(exc)
            finally:
                self.after(0,self._finish_preview,gen,result,error)
        threading.Thread(target=work,daemon=True).start()

    def _finish_preview(self,gen,result,error):
        self._busy_preview=False
        if self._is_closing or self._running: return
        if gen==self._generation:
            if result is not None:
                h,w,_=result.shape
                self.canvas.current=QPixmap.fromImage(QImage(result.data,w,h,w*3,QImage.Format_RGB888).copy())
                self.canvas.update()
                count=len(self._selected_source_paths)
                self.set_status(f"Đã xem trước nền · Ảnh 1/{count} · Giữ So sánh để xem gốc","green")
                if self._cache:
                    key,crop,mask=self._cache
                    if self._mask_edit and key!=self._mask_edit[0] and mask is not None:
                        self.set_status("Khung đã đổi · Sửa lại vùng chọn trước khi xuất.","orange")
                    if self._want_editor and mask is not None:
                        self._want_editor=False
                        self._open_editor(key,np.asarray(crop),np.asarray(mask),self._color(self._read_controls()))
            elif error:
                self._want_editor=False
                self._show_plain()
                self.set_status("Chưa tách nền · "+error,"orange")
        if self._queued_preview:
            self._queued_preview=False
            self._preview_timer.start(1)

    def _render_local(self,path,data,color,stop):
        with self._render_lock:
            portrait_mask.checkpoint(stop)
            p=self._compute_final_crop_params(data)
            file=Path(path)
            st=file.stat()
            key=(str(file.resolve()),st.st_size,st.st_mtime_ns,json.dumps(p,sort_keys=True),
                 data["auto_level"],data["manual_rot_override"],data["chk_cut"],
                 data["cut_engine"],data.get("studio",True))
            if self._cache and self._cache[0]==key:
                _,crop,mask=self._cache
            else:
                self._cache=None
                src=read_rgb(path)
                small=_downscale_preview_frame(np.asarray(src))
                lm=extract_preview_landmarks(small)
                if data["auto_level"] and not data["manual_rot_override"]:
                    p["final_rot_deg"]=self._compute_auto_rotation_deg(lm)
                portrait_mask.checkpoint(stop)
                crop=render(src,small.shape[1::-1],lm,p,(255,255,255))
                mask=None
                if data["chk_cut"]:
                    mask=portrait_mask.estimate(crop,self._probability,_guided_filter_gray,
                                                stop,data["cut_engine"],data.get("studio",True))
                portrait_mask.checkpoint(stop)
                self._cache=(key,crop,mask)
            if mask is None: return crop.copy(),None
            if self._mask_edit and not data.get("folder_mode"):
                saved_key,edited=self._mask_edit
                if saved_key==key:
                    mask=Image.fromarray(edited)
                elif key[0]==saved_key[0] and self._running:
                    raise ValueError("Khung hoặc ảnh đã thay đổi. Nhấn Sửa vùng chọn và Áp dụng lại.")
            return Image.composite(crop,Image.new("RGB",crop.size,color),mask),mask

    def _on_auto_level_toggled(self, checked):
        if not checked and not self._manual_rot_override:
            self.sld_rot_tune.blockSignals(True)
            self.sld_rot_tune.setValue(0)
            self.sld_rot_tune.blockSignals(False)
            self.lbl_rot_val.setText("0")
            self._on_tune_preview_changed()
        else:
            super()._on_auto_level_toggled(checked)

    def _compute_auto_rotation_deg(self, lm_data):
        return -super()._compute_auto_rotation_deg(lm_data)

    def _pick_preview_images(self):
        if self._running:
            return
        paths, _ = QFileDialog.getOpenFileNames(self,"Chọn ảnh","","Ảnh (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff)")
        if not paths:
            return
        try:
            self._forget_mask()
            self._selected_source_paths = paths
            self._set_preview_source_frame(np.asarray(read_rgb(paths[0])))
            self.filename.setText(Path(paths[0]).name)
            self.chk_batch.setChecked(False)
            self.set_status(f"Độc lập · {len(paths)} ảnh · {Path(paths[0]).name}", "blue")
        except Exception as exc:
            self._selected_source_paths = []
            self._schedule_preview()
            self.canvas.original=self.canvas.current=None
            self._preview_full_rgb=None
            self.canvas.update()
            QMessageBox.warning(self,"Lỗi đọc ảnh",str(exc))

    def _request_stop(self):
        _CANCEL_RUN.set()
        self._set_run_button("ĐANG DỪNG…", "#888888", False)

    def _local_start(self, data):
        try:
            batch = self.chk_batch.isChecked()
            if batch:
                if not self.batch_src_dir or not Path(self.batch_src_dir).is_dir():
                    raise ValueError("Hãy chọn thư mục ảnh.")
                paths = sorted(p for p in Path(self.batch_src_dir).iterdir() if p.is_file()
                               and p.suffix.lower() in {".jpg",".jpeg",".png",".bmp",".tif",".tiff",".webp"}
                               and not (len(p.stem) >= 16 and p.stem[-16:-12] == "_PM_"
                                        and all(c in "0123456789abcdef" for c in p.stem[-12:])))
            else:
                paths = data["selected_source_paths"]
                if not paths:
                    self._pick_preview_images()
                    if not self._selected_source_paths:
                        return
                    return self.run_process()
            if not paths:
                raise ValueError("Không có ảnh đầu vào.")
            dpi = data["target_dpi"]
            if not 1 <= dpi <= 65535:
                raise ValueError("DPI phải từ 1 đến 65535.")
            choice = data["choice"].strip()
            if choice not in {k.strip() for k in SPEC_DEFAULT} and not try_parse_size(choice,dpi):
                raise ValueError("Hãy chọn preset hoặc nhập kích thước như 4x6.")
            color=self._color(data)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,"Kiểm tra đầu vào",str(exc))
            return
        data["cut_engine"]=self.cut_engine.currentIndex()
        self._generation+=1
        self._preview_timer.stop()
        self._queued_preview=False
        data["studio"]=self.studio_edges.isChecked()
        self._want_editor=False
        data["folder_mode"]=batch
        data["keep_mask"]=self.keep_mask.isChecked()
        if data["chk_cut"] and data["cut_engine"]==1:
            self.set_status("Đang chuẩn bị IS-Net…","blue")
        self._running = True
        _CANCEL_RUN.clear()
        self._sync_mini_button()
        self._set_run_button("⏹ DỪNG","#c0392b",True)
        threading.Thread(target=self._local_worker,args=(paths,data,color),daemon=True).start()

    @staticmethod
    def _probability(rgb):
        with _MP_LOCK:
            if _stop_requested():
                raise InterruptedError()
            raw=_get_segmenter().process(rgb).segmentation_mask
            if raw is None:
                raise ValueError("MediaPipe không trả về mặt nạ")
            return raw.copy()

    def _local_worker(self, paths, data, color):
        outputs, errors = [], []
        try:
            for i,path in enumerate(paths,1):
                if _stop_requested():
                    break
                self.after(0,self.set_status,f"Độc lập · {i}/{len(paths)} · {Path(path).name}","blue")
                try:
                    out,mask=self._render_local(path,data,color,_stop_requested)
                    masks=[mask] if data["keep_mask"] and mask is not None else []
                    dest=save_jpeg(out,data["save_dir"],path,data["target_dpi"],_stop_requested)
                    outputs.append(dest)
                    if masks:
                        folder=dest.parent/"Masks"
                        try:
                            folder.mkdir(exist_ok=True)
                            masks[0].save(folder/(dest.stem+".png"))
                        except OSError as exc:
                            errors.append(f"{dest.name} đã lưu JPEG nhưng lỗi ghi mask — {exc}")
                except InterruptedError:
                    break
                except Exception as exc:
                    errors.append(f"{Path(path).name} — {exc}")
                    _log_error("Độc lập",errors[-1])
        finally:
            self.after(0,self._local_done,outputs,errors,len(paths),data["chk_reopen"],_stop_requested())

    def _local_done(self, outputs, errors, total, reopen, stopped):
        self.reset_button()
        label = "Đã dừng" if stopped else "Đã xuất"
        dest = str(outputs[-1] if total==1 else outputs[-1].parent) if outputs else ""
        self.set_status(f"{label} {len(outputs)}/{total} · {dest}", "orange" if errors or stopped else "green")
        if errors:
            QMessageBox.warning(self,"Lưu ý khi xuất ảnh", "\n".join(errors[:10]))
        if outputs and total==1 and reopen and not stopped:
            if hasattr(self,"viewer"):
                self.viewer.close()
                self.viewer.deleteLater()
            self.viewer = QLabel(self)
            self.viewer.setWindowFlags(Qt.Window)
            self.viewer.setWindowTitle(outputs[0].name)
            self.viewer.setPixmap(QPixmap(str(outputs[0])).scaled(640,720,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            self.viewer.show()

    def closeEvent(self,event):
        self._is_closing=True
        self._generation+=1
        self._preview_timer.stop()
        if self._busy_preview:
            event.ignore()
            QTimer.singleShot(150,self.close)
            return
        if self._running:
            self._request_stop()
            event.ignore()
            QTimer.singleShot(250,self.close)
        else:
            event.accept()

    def on_closing(self):
        self.close()


if __name__ == "__main__":
    try:
        app = QApplication(sys.argv)
        app.aboutToQuit.connect(release_all_resources)
        window = LocalPhotoApp() if LOCAL_MODE else PhotoApp()
        window.show()
        sys.exit(app.exec())
    except Exception as _gui_error:
        release_all_resources()
        _write_startup_error(_gui_error)
        raise