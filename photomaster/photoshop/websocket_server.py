"""Local UXP WebSocket transport and request correlation."""

import base64
import hashlib
import json
import socket
import struct
import threading
import time
import uuid

from photomaster.runtime import _stop_requested
from photomaster.paths import PS_ENTRY

UXP_WS_HOST = "127.0.0.1"
UXP_WS_PORT = 8765
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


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
        self._started = False
        self.on_connection_changed = None
        self.on_show_app = None
        self.on_document_changed = None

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
        accept = base64.b64encode(
            hashlib.sha1((ws_key + _WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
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
            raise ConnectionError(
                "Chưa kết nối tới plugin UXP 'PhotoMaster Bridge' trong Photoshop."
            )
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_frame(sock, data, opcode=0x1)

    def send_abort(self, req_id=None):
        # Do not wait for sendall or a busy socket lock on the Qt thread.
        with self._pending_lock:
            requests = []
            for key, slot in self._pending.items():
                if (
                    (req_id is None or req_id == key)
                    and not slot.get("aborting")
                    and not slot["event"].is_set()
                ):
                    slot["aborting"] = True
                    requests.append((key, slot["socket"]))

        def notify():
            for key, sock in requests:
                try:
                    self._send_frame(sock, json.dumps({"type": "abort", "reqId": key}).encode())
                except OSError:
                    pass

        if requests:
            threading.Thread(target=notify, daemon=True).start()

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
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        with self._pending_lock:
            for item in self._pending.values():
                if item["socket"] is not sock or item["event"].is_set():
                    continue
                item["response"] = {"ok": False, "disconnected": True}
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
            self._client_sock = sock
            self._connected.set()
        if old_sock is not None:
            try:
                with self._pending_lock:
                    for item in self._pending.values():
                        if item["socket"] is old_sock and not item["event"].is_set():
                            item["event"].set()
                try:
                    old_sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                old_sock.close()
            except Exception:
                pass
        self._notify_connection(True)
        confirmed = False
        try:
            self._send_frame(
                sock,
                json.dumps(
                    {"type": "sync_path", "pyPath": str(PS_ENTRY), "heartbeat": True}
                ).encode(),
            )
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
                if sock is not self._client_sock:
                    break
                mtype = msg.get("type")
                if mtype == "ping":
                    self._send_frame(sock, b'{"type":"pong"}')
                    continue
                req_id = msg.get("reqId")
                if mtype in ("bridge_ready", "active_doc") and sock is self._client_sock:
                    if not confirmed:
                        from tools.installation import mark_connected

                        mark_connected()
                        confirmed = True
                elif mtype == "document_changed":
                    if self.on_document_changed:
                        self.on_document_changed(msg.get("manualSync") is True, msg.get("events") is True)
                elif mtype == "progress":
                    with self._pending_lock:
                        slot = self._pending.get(req_id)
                        if slot and slot["socket"] is sock:
                            slot["step"] = msg.get("step", "")
                elif mtype == "done" and req_id:
                    with self._pending_lock:
                        slot = self._pending.get(req_id)
                        if slot is not None:
                            slot["response"] = msg
                            slot["event"].set()
                elif mtype in ("show_app", "trigger_run"):  # Old panel clicks may only raise the window.
                    cb = self.on_show_app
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
        with self._client_lock:
            sock = self._client_sock
        if sock is None:
            raise ConnectionError("Mất kết nối Photoshop.")
        slot = {"event": ev, "response": None, "socket": sock}
        slot["step"] = "đang gửi lệnh"
        with self._pending_lock:
            self._pending[req_id] = slot
        try:
            if _stop_requested():
                raise InterruptedError()
            self._send_frame(
                sock,
                json.dumps(
                    {
                        "type": "run_pipeline",
                        "reqId": req_id,
                        "jobId": job_id,
                        "items": items,
                        "config": config,
                    },
                    ensure_ascii=False,
                ).encode(),
            )
            deadline = time.monotonic() + timeout
            while not ev.is_set():
                if _stop_requested():
                    self.send_abort(req_id)
                    ev.wait(0.5)
                    raise InterruptedError("Đã dừng theo yêu cầu.")
                if time.monotonic() > deadline:
                    self.send_abort(req_id)
                    raise TimeoutError(
                        f"Photoshop phản hồi quá lâu sau {timeout:.0f}s tại bước: {slot['step']}"
                    )
                ev.wait(0.15)
            if _stop_requested():
                raise InterruptedError()
            if not slot["response"] or slot["response"].get("disconnected"):
                raise ConnectionError("Mất kết nối Photoshop.")
            resp = slot["response"]
            if resp.get("aborted"):
                raise InterruptedError("Đã dừng thao tác trong Photoshop.")
            if not resp.get("ok"):
                raise RuntimeError(resp.get("error") or "Lỗi không xác định từ UXP")
            return resp.get("result", "")
        finally:
            with self._pending_lock:
                self._pending.pop(req_id, None)
