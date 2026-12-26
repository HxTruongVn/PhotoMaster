"""First-run UI. Uses only the Python standard library, including Tcl/Tk."""

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, filedialog

from . import installation as cfg
from .setup_environment import run_app
from . import setup_jobs as jobs
from photomaster import __version__
from photomaster.icon_catalog import DEFAULT, ROOT as ICONS, asset, mapping

HELP = "https://developer.adobe.com/photoshop/uxp/2022/guides/devtool/installation/"
LOG = jobs.LOG
INK, GRAY, BLUE = "#17212f", "#5b6778", "#1f5fd6"
WHITE, PAPER = "#ffffff", "#f3f5f9"
SOFT, LINE = "#e8eefb", "#dde3ec"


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


def worker(events, check, repair=False):
    try:
        jobs.log("Kiểm tra môi trường" if check else "Thiết lập Python")
        with subprocess.Popen(
            installer_command(check) + (["--repair"] if repair else []),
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
                    jobs.log(line.strip())
                    events.put(("line", line.strip()))
            code = child.wait()
        events.put(("finished", code))
    except Exception as exc:
        events.put(("error", str(exc)))


def setup_icon(parent,key):
    """Keep first-run setup independent of Pillow and Qt, including Tk 8.6."""
    if not key:
        return None
    source=asset(key)
    if source and tk.TkVersion>=9 and key not in ("install","apply"):
        try:
            size=40 if key=="app" else 16
            return tk.PhotoImage(master=parent,file=str(source),format=("svg","-scaletoheight",size))
        except tk.TclError:
            pass
    data=mapping(ICONS/"setup.json").get(key)
    if not data and ICONS!=DEFAULT:
        data=mapping(DEFAULT/"setup.json").get(key)
    if isinstance(data,str):
        try:
            return tk.PhotoImage(master=parent,data=data,format="png")
        except tk.TclError:
            pass
    return None


class Wizard:
    def __init__(self, root, mode):
        self.root = root
        root.title(f"Photo Master   •   Thiết lập {__version__}")
        root.configure(bg=PAPER)
        self.mode = tk.StringVar(value=mode)
        self.busy = self.ready = self.waiting = False
        self.check = False
        self.events = queue.Queue()
        self.stopped = False
        self.on_result = None
        self.last_probe = 0
        self.probing = False
        self.error_detail = ""
        self.scan_id = 0
        self.bridge_buttons = []
        self.advanced = False
        self.bridge_ok = None
        head_box = tk.Frame(root, bg=WHITE, padx=24, pady=14)
        head_box.pack(fill="x")
        self.logo=setup_icon(root,"app")
        if self.logo:
            root.iconphoto(True, self.logo)
            tk.Label(head_box, image=self.logo, bg=WHITE).pack()
        self.label(head_box, "Photo Master", 18, INK, True).pack()
        self.step = self.label(head_box, "")
        self.step.pack()
        body = tk.Frame(root, bg=PAPER, padx=20, pady=14)
        body.pack(fill="both", expand=True)

        pick = self.card(body, "1. Bạn muốn làm việc theo cách nào?")
        row = tk.Frame(pick, bg=WHITE)
        row.pack(fill="x")
        for column, (name, hint, value) in enumerate(
            [
                ("Dùng độc lập", "Không cần Photoshop", "Standalone"),
                ("Dùng với Photoshop", "Cài thêm PhotoMaster Bridge", "Photoshop"),
            ]
        ):
            tk.Radiobutton(
                row,
                text=f"{name}\n{hint}",
                variable=self.mode,
                value=value,
                command=self.refresh,
                indicatoron=False,
                font=("Segoe UI", 11),
                bg=WHITE,
                fg=INK,
                selectcolor=SOFT,
                activebackground=SOFT,
                relief="solid",
                offrelief="solid",
                overrelief="solid",
                borderwidth=1,
                padx=12,
                pady=10,
                cursor="hand2",
            ).grid(row=0, column=column, sticky="ew", padx=(0, 8) if column == 0 else 0)
            row.columnconfigure(column, weight=1, uniform="mode")

        app = self.app = self.card(body, "2. Chuẩn bị ứng dụng")
        self.location = tk.StringVar(value=str(cfg.ROOT))
        self.status = self.label(app, "", 13, BLUE, True)
        self.status.pack(anchor="w")
        self.note = self.label(app, "")
        self.note.pack(anchor="w", pady=(2, 6))
        self.progress = ttk.Progressbar(app, mode="indeterminate")
        self.progress.pack(fill="x")

        self.uxp = self.card(body, "3. Kết nối Photoshop")
        self.plugin_dir = None
        self.candidates = []
        self.bridge_path = tk.StringVar(value="Chưa chọn nơi cài Bridge")
        self.label(self.uxp, "Đóng Photoshop, chọn nơi cài plugin, rồi bấm nút bên dưới. Sau đó mở lại Photoshop.").pack(anchor="w")
        dest = tk.Frame(self.uxp, bg=WHITE)
        dest.pack(fill="x", pady=8)
        self.targets = ttk.Combobox(dest, textvariable=self.bridge_path, state="readonly", width=40)
        self.targets.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.targets.bind("<<ComboboxSelected>>", self.select_target)
        choose = self.button(dest, "Chọn thư mục…", self.choose_bridge)
        choose.pack(side="left", padx=(0, 8))
        self.sync_button = self.button(dest, "Cài Bridge", self.require_bridge, True)
        self.sync_button.pack(side="left")
        self.bridge_buttons.append(choose)
        self.scanned = False
        self.link = self.label(self.uxp, "", 10, BLUE, True)
        self.link.pack(anchor="w")

        more = tk.Frame(self.uxp, bg=WHITE)

        def toggle():
            if more.winfo_manager():
                more.pack_forget()
            else:
                more.pack(fill="x", pady=(6, 0))
            self.refresh()

        self.button(self.uxp, "Gặp khó khăn? Xem cách làm thủ công", toggle).pack(anchor="w", pady=(6, 0))
        self.label(
            more,
            "Nạp thủ công: mở UXP Developer Tool → Add Plugin → chọn manifest.json → Load.\n"
            f"Trong PhotoMaster Bridge, bấm Chọn Photo Master… → {cfg.APP_PS.name}.",
        ).pack(anchor="w", pady=(0, 6))
        tools = tk.Frame(more, bg=WHITE)
        tools.pack(fill="x")
        for title, callback in [
            ("Tải UXP Developer Tool", lambda: webbrowser.open(HELP)),
            ("Tìm manifest.json", self.locate_bridge),
            ("Tìm ứng dụng", lambda: self.locate(cfg.APP_PS)),
            ("Chọn Photoshop.exe…", self.select_ps),
        ]:
            b = self.button(tools, title, callback)
            b.pack(side="left", padx=(0, 6))
            self.bridge_buttons.append(b)

        self.bottom = tk.Frame(body, bg=PAPER)
        self.bottom.pack(fill="x", pady=(4, 0))
        self.main = self.button(self.bottom, "Kiểm tra", self.action, True)
        self.main.configure(font=("Segoe UI", 12, "bold"), pady=11)
        self.main.pack(fill="x", pady=(0, 8))
        def toggle_advanced():
            self.advanced = not self.advanced
            self.refresh()

        self.more_button = self.button(self.bottom, "Cài đặt và trợ giúp", toggle_advanced)
        self.more_button.pack(pady=(0, 6))
        self.extra = tk.Frame(self.bottom, bg=PAPER)
        self.button(self.extra, "Xem nhật ký", self.log).pack(side="left")
        if not cfg.FROZEN:
            from .maintenance_window import show as manage

            self.manage = self.button(self.extra, "Quản lý cài đặt…", lambda: manage(self))
            self.manage.pack(side="left", padx=6)
        self.button(self.extra, "Đóng", self.close).pack(side="right")
        root.bind("<Return>", lambda _e: self.action())
        root.bind("<Escape>", lambda _e: self.close())
        root.resizable(False, False)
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

    def card(self, parent, title):
        box = tk.Frame(parent, bg=WHITE, padx=16, pady=12, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="x", pady=(0, 10))
        self.label(box, title, 11, INK, True).pack(anchor="w", pady=(0, 8))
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
        key={"Chọn thư mục…":"folder","Cài Bridge":"install","Kiểm tra":"apply",
             "Cài đặt và trợ giúp":"settings","Quản lý cài đặt…":"settings",
             "Xem nhật ký":"log","Đóng":"close"}.get(text)
        image=setup_icon(parent,key)
        b=tk.Button(
            parent,
            image=image,
            compound="left",
            text=text,
            command=callback,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            padx=12,
            pady=7,
            bg=BLUE if primary else SOFT,
            fg=WHITE if primary else INK,
            font=("Segoe UI", 10, "bold"),
        )

        b.icon_image=image
        return b

    def refresh(self):
        ps = self.mode.get() == "Photoshop"
        if ps:
            self.sync_button.configure(state="disabled" if self.busy else "normal")
            for b in self.bridge_buttons:
                b.configure(state="disabled" if self.busy else "normal")
            self.targets.configure(state="disabled" if self.busy else "readonly")
            if not self.scanned and not self.busy:
                self.scan_bridge()
        if hasattr(self, "manage"):
            self.manage.configure(state="disabled" if self.busy else "normal")
        need_bridge = ps and self.ready and self.bridge_ok is False
        compact = self.ready and not need_bridge and not self.advanced
        self.app.pack_forget()
        self.uxp.pack_forget()
        self.extra.pack_forget()
        if not compact:
            if not need_bridge or self.advanced:
                self.app.pack(fill="x", before=self.bottom, pady=(0, 10))
            if ps and (self.ready or self.advanced):
                self.uxp.pack(fill="x", before=self.bottom, pady=(0, 10))
        if self.advanced or not self.ready:
            self.extra.pack(fill="x")
        self.step.configure(
            text="Bước 2/3  •  Chuẩn bị ứng dụng"
            if not self.ready
            else "Bước 3/3  •  Nối với Photoshop"
            if need_bridge
            else "Sẵn sàng"
        )
        if need_bridge and not self.advanced:
            self.sync_button.pack_forget()  # tránh hai nút cài cùng lúc
        else:
            self.sync_button.pack(side="left")
        self.more_button.configure(text="Thu gọn" if self.advanced else "Cài đặt và trợ giúp")
        self.main.configure(
            state="disabled" if self.busy else "normal",
            text="Đang xử lý…"
            if self.busy
            else ("Cài plugin và mở" if need_bridge else "Mở Photo Master")
            if self.ready
            else "Cài đặt / sửa lỗi",
        )
        self.root.update_idletasks()
        y = max(
            0,
            min(self.root.winfo_y(), self.root.winfo_screenheight() - self.root.winfo_reqheight() - 55),
        )
        self.root.geometry(f"+{max(0, self.root.winfo_x())}+{y}")

    def scan_bridge(self):
        self.scanned = True
        self.scan_id += 1
        token = self.scan_id
        self.link.configure(text="Đang tìm thư mục Adobe… Có thể chọn nơi cài trực tiếp.")

        def inspect():
            try:
                configured, candidates, choices = jobs.scan()
                folder = configured or (candidates[0] if len(candidates) == 1 else None)
                status = (
                    jobs.status(folder)
                    if folder
                    else (
                        "Có nhiều Bridge, hãy chọn bản đang dùng."
                        if candidates
                        else "Chọn nơi cài Bridge để tiếp tục."
                    )
                )
                result = (folder, candidates, choices, status)
            except Exception as exc:
                result = (None, [], [], "Không tìm tự động được vị trí Bridge. Chọn nơi cài…")
                jobs.log(exc)
            self.events.put(("scan", (token, result)))

        threading.Thread(target=inspect, daemon=True).start()

    def select_target(self, *_):
        from pathlib import Path

        self.scan_id += 1
        self.plugin_dir = Path(self.bridge_path.get())
        self.link.configure(text="Bấm Cài / cập nhật để kiểm tra và đồng bộ.")

    def choose_bridge(self, after=None):
        if self.busy:
            return
        selected = filedialog.askdirectory(
            parent=self.root, title="Chọn thư mục plugin Adobe hoặc PhotoMasterBridge", mustexist=True
        )
        if selected:
            self.sync_bridge(selected, after, selected=True)

    def sync_bridge(self, folder, after=None, selected=False):
        self.scan_id += 1

        def done(result):
            if result is None:
                return
            target, backup, status = result
            self.plugin_dir = target
            self.bridge_path.set(str(target))
            self.link.configure(text=status, fg=BLUE)
            self.bridge_ok = status.startswith("Tệp")
            self.refresh()
            if backup:
                messagebox.showinfo(
                    "Đã cập nhật Bridge", "Đã sao lưu tại\n" + str(backup), parent=self.root
                )
            if after:
                after()

        self.run_job("Đang kiểm tra Bridge…", lambda job: jobs.sync(job, folder, selected), done)

    def require_bridge(self, after=None):
        if self.busy:
            return
        if not self.plugin_dir:
            return self.choose_bridge(after)
        self.sync_bridge(self.plugin_dir, after)

    def locate_bridge(self):
        self.require_bridge(lambda: self.locate(self.plugin_dir / "manifest.json"))

    def select_ps(self):
        path = filedialog.askopenfilename(
            title="Chọn Photoshop.exe nếu ứng dụng không tự tìm thấy",
            filetypes=[("Adobe Photoshop", "Photoshop.exe")],
        )
        if path and not self.busy:
            try:
                cfg.set_photoshop(path)
                self.plugin_dir = None
                self.bridge_path.set("Chưa chọn nơi cài Bridge")
                self.scan_bridge()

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

    def phase(self, title):
        self.phase_text = title
        self.since = time.monotonic()
        self.status.configure(fg=BLUE, text=title)

    def begin(self, label, check=False):
        self.check = check
        self.busy = True
        self.waiting = False
        self.error_detail = ""
        self.phase(label)
        self.note.configure(text="Có thể di chuyển cửa sổ hoặc mở Nhật ký trong lúc chờ.")
        self.progress.configure(mode="indeterminate")
        self.progress.start(35)
        self.refresh()

    def run_job(self, label, work, done):
        if self.busy:
            return
        self.begin(label)
        self.on_result = done
        jobs.Job(self.events, self.root.winfo_id()).start(label, work)

    def start(self, check, repair=False):
        self.begin("Đang kiểm tra môi trường…" if check else "Đang thiết lập ứng dụng…", check)
        threading.Thread(target=worker, args=(self.events, check, repair), daemon=True).start()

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
                text="Bấm Cài đặt để tạo hoặc sửa .venv và tải thư viện còn thiếu. Cần Internet khi tải."
            )
        else:
            self.status.configure(text="Chưa hoàn tất", fg="#ae3a24")
            self.note.configure(
                text=detail
                or "Kiểm tra mạng, quyền ghi và Nhật ký. Đóng ứng dụng đang chạy rồi thử lại."
            )
        self.refresh()

    def dispatch(self, kind, value):
        if kind == "scan":
            token, (folder, candidates, choices, status) = value
            if token == self.scan_id:
                self.candidates = candidates
                self.plugin_dir = folder
                self.bridge_path.set(str(folder or "Chưa chọn nơi cài Bridge"))
                self.targets.configure(values=[str(f) for f in choices])
                self.link.configure(text=status)
                self.bridge_ok = status.startswith("Tệp")
                self.refresh()
        elif kind == "confirm":
            title, text, reply = value
            answer = False
            try:
                answer = messagebox.askokcancel(title, text, parent=self.root)
            finally:
                reply.put(answer)
        elif kind == "stage":
            self.phase(value)
        elif kind == "line":
            if value.startswith("SETUP_TIMEOUT "):
                self.error_detail = value[14:]
            if value.startswith("Creating .venv"):
                self.phase("Đang tạo môi trường Python…")
            elif value.startswith("Installing missing"):
                self.phase("Đang tải thư viện…")
            elif value.startswith("Installing collected"):
                self.phase("Đang cài thư viện…")
            elif value.startswith("Successfully installed"):
                self.phase("Đang kiểm tra sau cài đặt…")
            self.note.configure(text=value[:90])
        elif kind in ("done", "failed"):
            callback, self.on_result = self.on_result, None
            self.check = True
            self.finish(0 if self.ready else 2)
            if kind == "failed":
                self.status.configure(text="Chưa hoàn tất", fg="#ae3a24")
                self.note.configure(text=value[:160])
                messagebox.showerror("Chưa hoàn tất", value, parent=self.root)
            elif callback:
                callback(value)
        elif kind == "error":
            self.finish(1, value)
        elif kind == "finished":
            self.finish(value, self.error_detail)
        elif kind == "connected":
            self.probing = False
            if self.waiting and value:
                self.waiting = False
                self.link.configure(text="Đã nhận kết nối từ Photoshop.", fg="#087354")

    def poll(self):
        try:
            # Never drain an unbounded backlog of pip output in a single Tk callback.
            for _ in range(24):
                try:
                    kind, value = self.events.get_nowait()
                except queue.Empty:
                    break
                self.dispatch(kind, value)
                if self.stopped:
                    return
            now = time.monotonic()
            if self.busy:
                self.status.configure(text=f"{self.phase_text}  {int(now - self.since)} s")
            if self.waiting and not self.probing and now - self.last_probe >= 1:
                self.probing = True
                self.last_probe = now

                def probe():
                    try:
                        ready = cfg.bridge_ready()
                    except Exception:
                        ready = False
                    self.events.put(("connected", ready))

                threading.Thread(target=probe, daemon=True).start()
        finally:
            if not self.stopped:
                self.root.after(100, self.poll)

    def action(self):
        if self.busy:
            return
        mode = self.mode.get()
        if mode == "Photoshop":
            self.require_bridge(lambda: self.proceed(mode))
        else:
            self.proceed(mode)

    def proceed(self, mode):
        if not self.ready:
            if cfg.FROZEN:
                self.finish(0)
            else:
                self.start(False)
            return

        def launch(job):
            waiting = mode == "Photoshop" and not cfg.bridge_ready()
            run_app(mode)
            return waiting

        def opened(waiting):
            self.waiting = waiting
            if waiting:
                self.link.configure(text="Đang chờ Bridge. Hãy hoàn tất các bước ở trên.")
            else:
                self.shutdown()

        self.run_job("Đang mở Photo Master…", launch, opened)

    def shutdown(self):
        self.stopped = True
        self.root.destroy()

    def close(self):
        if self.busy and not self.check:
            messagebox.showinfo(
                "Đang xử lý",
                "Vui lòng chờ bước ghi tệp hoàn tất. Có thể mở Nhật ký để xem tiến độ.",
                parent=self.root,
            )
        else:
            self.shutdown()


def show(mode):
    root = tk.Tk()
    Wizard(root, mode)
    root.mainloop()
