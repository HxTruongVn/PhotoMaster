"""First-run UI. Uses only the Python standard library, including Tcl/Tk."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, filedialog

from . import installation as cfg, bridge_install as bridge
from .setup_environment import run_app

HELP = "https://developer.adobe.com/photoshop/uxp/2022/guides/devtool/installation/"
LOG = (cfg.USER_DIR / "logs" / "launcher.log") if cfg.FROZEN else cfg.ROOT / "setup.log"
INK, GRAY, BLUE = "#162c43", "#425973", "#065db7"
WHITE, PAPER = "#ffffff", "#eef3f8"


def installer_command(check):
    command = [
        getattr(sys, "_base_executable", sys.executable),
        "-I",
        "-u",
        str(cfg.ROOT / "tools" / "setup_environment.py"),
        "Standalone",
        "--check",
    ]
    if check:
        command.append("--ready-only")
    return command


def worker(events, check):
    try:
        with subprocess.Popen(
            installer_command(check),
            cwd=cfg.ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as child:
            for line in child.stdout:
                if line.strip():
                    events.put(("line", line.strip()))
            code = child.wait()
        events.put(("finished", code))
    except OSError as exc:
        events.put(("error", str(exc)))


class Wizard:
    def __init__(self, root, mode):
        self.root = root
        root.title("Photo Master   •   Thiết lập 3.6")
        root.configure(bg=PAPER)
        self.mode = tk.StringVar(value=mode)
        self.busy = self.ready = self.waiting = False
        self.events = queue.Queue()
        head = tk.Frame(root, bg=INK, padx=24, pady=15)
        head.pack(fill="x")
        self.label(head, "Photo Master", 18, WHITE, True, INK).pack(side="left")
        self.label(head, "THIẾT LẬP    /    3.6", 10, "#b5d8ff", True, INK).pack(side="right")
        body = tk.Frame(root, bg=PAPER, padx=20, pady=12)
        body.pack(fill="both", expand=True)
        options = tk.Frame(body, bg=PAPER)
        options.pack(fill="x", pady=(0, 10))
        for name, value in [("Độc lập", "Standalone"), ("Kết nối Photoshop", "Photoshop")]:
            tk.Radiobutton(
                options,
                text=name,
                variable=self.mode,
                value=value,
                command=self.refresh,
                font=("Segoe UI", 11, "bold"),
                bg=PAPER,
                fg=INK,
                activebackground=PAPER,
                selectcolor=WHITE,
                cursor="hand2",
            ).pack(side="left", padx=(0, 18))

        app = self.card(body, "01    Môi trường ứng dụng")
        self.label(
            app,
            "Photo Master đã đóng gói • Dùng môi trường đi kèm"
            if cfg.FROZEN
            else f"Python {sys.version.split()[0]}   •   Dùng chung .venv cho cả hai chế độ",
        ).pack(anchor="w")
        path = ttk.Entry(app, textvariable=self.path_var(), state="readonly", width=72)
        path.pack(fill="x", pady=(7, 8))
        self.status = self.label(app, "", 10, BLUE, True)
        self.status.pack(anchor="w")
        self.progress = ttk.Progressbar(app, mode="indeterminate")
        self.progress.pack(fill="x", pady=6)
        self.note = self.label(app, "")
        self.note.pack(anchor="w")
        self.uxp = self.card(body, "02    PhotoMaster Bridge")
        self.plugin_dir = bridge.configured()
        self.bridge_path = tk.StringVar(value=str(self.plugin_dir or "Chưa chọn nơi cài Bridge"))
        dest = tk.Frame(self.uxp, bg=WHITE)
        dest.pack(fill="x", pady=4)
        self.button(dest, "Chọn nơi cài…", self.choose_bridge, True).pack(side="left", padx=(0, 8))
        ttk.Entry(dest, textvariable=self.bridge_path, state="readonly", width=36).pack(
            side="left", fill="x", expand=True
        )
        for step in (
            "1. Chọn thư mục cha để chép Bridge hoặc chọn thư mục Bridge đã có.",
            "2. Mở Photoshop. Trong UXP Developer Tool, chọn Add Plugin → manifest.json tại nơi cài → Load.",
            f"3. Mở PhotoMaster Bridge → Chọn Photo Master… → {cfg.APP_PS.name}.",
        ):
            self.label(self.uxp, step).pack(anchor="w")
        row = tk.Frame(self.uxp, bg=WHITE)
        row.pack(fill="x", pady=(8, 2))
        for title, callback in [
            ("Cài UXP", lambda: webbrowser.open(HELP)),
            ("Chọn PS…", self.select_ps),
            ("Tìm manifest.json", self.locate_bridge),
            ("Tìm ứng dụng", lambda: self.locate(cfg.APP_PS)),
        ]:
            self.button(row, title, callback).pack(side="left", padx=(0, 6))
        self.link = self.label(self.uxp, "", 10, BLUE, True)
        self.link.pack(anchor="w", pady=(7, 0))
        self.bottom = tk.Frame(body, bg=PAPER)
        self.bottom.pack(fill="x", pady=(6, 0))
        self.button(self.bottom, "Nhật ký", self.log).pack(side="left")
        self.main = self.button(self.bottom, "Kiểm tra", self.action, True)
        self.main.pack(side="right")
        self.button(self.bottom, "Đóng", self.close).pack(side="right", padx=8)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        root.update_idletasks()
        root.geometry(
            f"+{max(0, (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2)}+{max(0, (root.winfo_screenheight() - root.winfo_reqheight()) // 3)}"
        )
        if cfg.FROZEN:
            self.finish(0)
        else:
            self.start(True)
        root.after(120, self.poll)

    def path_var(self):
        self.location = tk.StringVar(value=str(cfg.ROOT))
        return self.location

    def card(self, parent, title):
        box = tk.Frame(parent, bg=WHITE, padx=16, pady=10)
        box.pack(fill="x", pady=(0, 8))
        self.label(box, title, 12, INK, True).pack(anchor="w", pady=(0, 4))
        return box

    @staticmethod
    def label(parent, text, size=10, color=GRAY, bold=False, bg=WHITE):
        return tk.Label(
            parent,
            text=text,
            fg=color,
            bg=bg,
            justify="left",
            wraplength=565,
            font=("Segoe UI", size, "bold" if bold else "normal"),
        )

    @staticmethod
    def button(parent, text, callback, primary=False):
        return tk.Button(
            parent,
            text=text,
            command=callback,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            padx=12,
            pady=7,
            bg=BLUE if primary else "#dce8f5",
            fg=WHITE if primary else INK,
            font=("Segoe UI", 10, "bold"),
        )

    def refresh(self):
        ps = self.mode.get() == "Photoshop"
        if ps:
            if not self.uxp.winfo_manager():
                self.uxp.pack(fill="x", before=self.bottom, pady=(0, 8))
            self.link.configure(
                text="Đã từng kết nối từ thư mục này."
                if cfg.bridge_ready()
                else "Chưa xác nhận kết nối. Có thể mở ứng dụng trước khi nạp Bridge."
            )
        else:
            self.uxp.pack_forget()
        self.main.configure(
            state="disabled" if self.busy else "normal",
            text="Đang xử lý…"
            if self.busy
            else ("Mở cùng Photoshop" if ps else "Mở Photo Master")
            if self.ready
            else "Cài đặt / sửa lỗi",
        )
        self.root.update_idletasks()
        y = max(
            0,
            min(self.root.winfo_y(), self.root.winfo_screenheight() - self.root.winfo_reqheight() - 55),
        )
        self.root.geometry(f"+{max(0, self.root.winfo_x())}+{y}")

    def choose_bridge(self):
        initial = self.plugin_dir.parent if self.plugin_dir else bridge.CONFIG.parent
        selected = filedialog.askdirectory(
            parent=self.root,
            title="Chọn nơi chép PhotoMasterBridge hoặc thư mục Bridge đã có",
            initialdir=str(initial if initial.is_dir() else initial.parent),
            mustexist=True,
        )
        if not selected:
            return False
        try:
            folder = bridge.destination(selected)
            backup = None
            if bridge.valid(folder):
                update = False
                if not bridge.identical(folder):
                    update = messagebox.askyesnocancel(
                        "Đã có PhotoMaster Bridge",
                        f"{folder}\n\nCó — sao lưu và cập nhật 5 tệp. Hãy Unload Bridge trước.\nKhông — dùng bản đang có.\nCancel — hủy.",
                        parent=self.root,
                    )
                    if update is None:
                        return False
                if update:
                    backup = bridge.install(folder, update=True)
                else:
                    bridge.remember(folder)
            else:
                if not messagebox.askokcancel(
                    "Cài PhotoMaster Bridge",
                    f"Chép 5 tệp plugin vào thư mục sau?\n\n{folder}",
                    parent=self.root,
                ):
                    return False
                bridge.install(folder)
            self.plugin_dir = folder
            self.bridge_path.set(str(folder))
            if backup:
                messagebox.showinfo("Đã sao lưu Bridge", str(backup), parent=self.root)
            self.link.configure(
                text="Đã lưu vị trí. Dùng Tìm manifest.json để nạp trong UXP Developer Tool.",
                fg="#087354",
            )
            return True
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Chưa cài được Bridge", str(exc), parent=self.root)
            return False

    def require_bridge(self):
        if self.plugin_dir and bridge.valid(self.plugin_dir):
            if cfg.FROZEN and not bridge.identical(self.plugin_dir):
                if not messagebox.askokcancel(
                    "Kiểm tra Bridge",
                    "Bridge đã chọn khác bản đi kèm. Để mở EXE, hãy dùng Bridge 3.6. Bấm OK để chọn và kiểm tra bản cài.",
                    parent=self.root,
                ):
                    return False
                return self.choose_bridge()
            return True
        return self.choose_bridge()

    def locate_bridge(self):
        if self.require_bridge():
            self.locate(self.plugin_dir / "manifest.json")

    def select_ps(self):
        path = filedialog.askopenfilename(
            title="Chọn Photoshop.exe nếu ứng dụng không tự tìm thấy",
            filetypes=[("Adobe Photoshop", "Photoshop.exe")],
        )
        if path:
            try:
                cfg.set_photoshop(path)
                self.link.configure(text="Đã lưu cho lần mở tiếp theo · " + path)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Đường dẫn Photoshop", str(exc))

    def locate(self, path):
        if not path.is_file():
            messagebox.showerror("Thiếu tệp", f"Hãy giải nén đầy đủ bộ Photo Master.\n{path}")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(str(path))
        self.root.update_idletasks()
        self.link.configure(text="Đã sao chép đường dẫn. Dán bằng Ctrl+V trong hộp chọn tệp.")
        try:
            subprocess.Popen(["explorer.exe", "/select,", str(path)])
        except OSError:
            os.startfile(path.parent)

    def log(self):
        if LOG.is_file():
            subprocess.Popen(["notepad.exe", str(LOG)])
        else:
            messagebox.showinfo("Nhật ký", "Chưa có nhật ký cài đặt.")

    def start(self, check):
        self.check = check
        self.busy = True
        self.status.configure(
            fg=BLUE, text="Đang kiểm tra môi trường…" if check else "Đang thiết lập ứng dụng…"
        )
        self.note.configure(
            text="Kiểm tra trên máy, chưa tải thư viện."
            if check
            else "Giữ cửa sổ này mở đến khi hoàn tất."
        )
        self.progress.configure(mode="indeterminate")
        self.progress.start(14)
        self.refresh()
        threading.Thread(target=worker, args=(self.events, check), daemon=True).start()

    def finish(self, code, detail=""):
        self.busy = False
        self.ready = code == 0
        self.progress.stop()
        self.progress.configure(mode="determinate", value=100 if self.ready else 0)
        if self.ready:
            self.status.configure(text="Sẵn sàng", fg="#087354")
            self.note.configure(
                text="Đã có môi trường và thư viện bắt buộc. Chọn chế độ rồi mở ứng dụng."
            )
        elif self.check and code == 2:
            self.status.configure(text="Cần thiết lập môi trường", fg=BLUE)
            self.note.configure(
                text=("Đã đổi vị trí thư mục. Môi trường cũ sẽ được đổi tên. " if cfg.moved() else "")
                + "Bấm Cài đặt để tạo hoặc sửa .venv và tải thư viện còn thiếu. Cần Internet khi tải."
            )
        else:
            self.status.configure(text="Chưa hoàn tất", fg="#ae3a24")
            self.note.configure(
                text=detail
                or "Kiểm tra mạng, quyền ghi và Nhật ký. Đóng ứng dụng đang chạy rồi thử lại."
            )
        self.refresh()

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get_nowait()
            if kind == "line" and not self.check:
                try:
                    with LOG.open("a", encoding="utf-8") as log:
                        log.write(value + "\n")
                except OSError:
                    pass
                if value.startswith("Creating .venv"):
                    self.status.configure(text="Đang tạo môi trường Python…")
                elif value.startswith(("Installing missing", "Collecting", "Downloading")):
                    self.status.configure(text="Đang tải thư viện…")
                elif value.startswith("Installing collected"):
                    self.status.configure(text="Đang cài thư viện…")
                elif value.startswith("Successfully installed"):
                    self.status.configure(text="Đang kiểm tra sau cài đặt…")
                self.note.configure(text=value[:84])
            elif kind == "error":
                self.finish(1, value)
            elif kind == "finished":
                self.finish(value)
        if self.waiting and cfg.bridge_ready():
            self.waiting = False
            self.link.configure(text="Đã nhận kết nối từ Photoshop.", fg="#087354")
        self.root.after(200, self.poll)

    def action(self):
        if self.busy:
            return
        ps = self.mode.get() == "Photoshop"
        if ps and not self.require_bridge():
            return
        if not self.ready:
            if cfg.FROZEN:
                self.finish(0)
                return
            self.start(False)
            return
        try:
            self.waiting = ps and not cfg.bridge_ready()
            run_app(self.mode.get())
        except OSError as exc:
            self.finish(1, str(exc))
            return
        if self.waiting:
            self.link.configure(text="Đang chờ Bridge. Hãy hoàn tất các bước ở trên.")
        else:
            self.root.destroy()

    def close(self):
        if self.busy and not self.check:
            messagebox.showinfo("Đang cài đặt", "Vui lòng đợi cài đặt hoàn tất trước khi đóng.")
        else:
            self.root.destroy()


def show(mode):
    root = tk.Tk()
    Wizard(root, mode)
    root.mainloop()
