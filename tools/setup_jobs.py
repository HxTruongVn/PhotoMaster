"""Background jobs for Setup. No Tk object is accessed by the worker."""

import queue
import threading
import time
import traceback
from pathlib import Path
from . import bridge_install as bridge, bridge_targets, installation as cfg

LOG = (cfg.USER_DIR / "logs" / "launcher.log") if cfg.FROZEN else cfg.ROOT / "setup.log"


def log(line):
    try:
        with LOG.open("a", encoding="utf-8") as out:
            out.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(line) + "\n")
    except OSError:
        pass


class Job:
    def __init__(self, events, owner):
        self.events = events
        self.owner = owner

    def stage(self, label):
        self.events.put(("stage", label))
        log(label)

    def ask(self, title, text):
        reply = queue.Queue(maxsize=1)
        self.events.put(("confirm", (title, text, reply)))
        return reply.get()

    def execute(self, label, fn):
        try:
            self.stage(label)
            result = fn(self)
            log("OK · " + label)
            self.events.put(("done", result))
        except Exception as e:
            log(traceback.format_exc())
            self.events.put(("failed", str(e) or type(e).__name__))

    def start(self, label, fn):
        threading.Thread(target=self.execute, args=(label, fn), daemon=True).start()

    def elevate(self, folder):
        from .bridge_admin import request

        if not self.ask(
            "Quyền ghi của Windows",
            f"Cho phép Windows hỏi quyền quản trị để chép 5 tệp Bridge?\n\n{folder}",
        ):
            raise InterruptedError("Đã hủy yêu cầu quyền. Chưa cài Bridge.")
        self.stage("Đang chờ Windows cấp quyền hoặc chép Bridge…")
        return request(folder, self.owner)


def scan():
    parents = bridge_targets.roots()
    candidates = bridge_targets.detect(parents)
    configured = bridge.configured()
    if configured == bridge.SOURCE.resolve():
        configured = None
    choices = list(candidates)
    for parent in parents:
        if parent.name.casefold() not in ("plug-ins", "plugins", "external"):
            continue
        if parent.name == "Plugins" and parent.parent.name == "UXP":
            continue
        target = parent / "PhotoMasterBridge"
        if not target.exists() and target != bridge.SOURCE.resolve():
            choices.append(target)
    return configured, candidates, list(dict.fromkeys(choices))


def status(folder):
    if not bridge.identical(folder):
        return (
            "Cần đồng bộ Bridge · "
            + (bridge.version(folder) or "Thiếu tệp")
            + " → "
            + bridge.version(bridge.SOURCE)
        )
    if bridge.configured() != folder:
        return "Tìm thấy Bridge phù hợp. Bấm Cài / cập nhật để dùng lại."
    if cfg.bridge_ready():
        return "Tệp Bridge đã khớp · App từng kết nối Photoshop."
    return "Tệp đã khớp · Chưa xác nhận kết nối Photoshop."


def sync(job, folder, selected=False):
    from .setup_environment import setup_lock

    folder = bridge.destination(Path(folder)) if selected else Path(folder)
    if folder == bridge.SOURCE.resolve():
        raise ValueError("Hãy chọn nơi cài Bridge ngoài thư mục mã nguồn.")
    old = bridge.version(folder)
    new = bridge.version(bridge.SOURCE)
    log(f"Bridge {old or 'new'} -> {new} · {folder}")
    same = bridge.identical(folder)
    if not same:
        bridge.validate_target(folder)
        action = "Sao lưu và cập nhật" if old else "Cài"
        if not job.ask(
            "PhotoMaster Bridge",
            f"{action} Bridge {new} tại đây?\n\n{folder}\n\nĐóng Photoshop hoặc Unload plugin trước khi tiếp tục.",
        ):
            return None
    job.stage("Đang kiểm tra tệp Bridge…" if same else "Đang sao lưu và chép Bridge…")
    with setup_lock():
        if same:
            if not bridge.identical(folder):
                raise ValueError("Bridge vừa thay đổi, hãy kiểm tra lại.")
            if bridge.configured() != folder:
                bridge.remember(folder)
            backup = None
        else:
            backup = bridge.install(folder, update=bool(old), elevate=job.elevate)
    job.stage("Đang xác minh 5 tệp Bridge…")
    return folder, backup, status(folder)
