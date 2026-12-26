"""Maintenance commands for the unpacked Windows source distribution."""

from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from . import maintenance as m, installation as cfg, bridge_install as bridge
from .setup_environment import setup_lock
from photomaster import __version__


def show(w):
    if w.busy or cfg.FROZEN:
        return

    def inspect(job):
        root = cfg.ROOT.resolve()
        return (
            root,
            m.installed(root),
            bridge.configured(),
            (root / m.BACKUP).is_file(),
            cfg.LOCATION.is_file(),
        )

    w.run_job("Đang đọc thông tin bản cài…", inspect, lambda settings: panel(w, *settings))


def panel(w, root, managed, registered, can_rollback, has_env):
    box = tk.Toplevel(w.root)
    box.title("Quản lý Photo Master")
    box.configure(bg="white", padx=20, pady=16)
    box.transient(w.root)
    box.grab_set()
    box.resizable(False, False)

    def label(text):
        tk.Label(
            box,
            text=text,
            bg="white",
            fg="#162c43",
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
            wraplength=550,
        ).pack(fill="x", pady=4)

    label(
        "Photo Master " + __version__ + "   •   " + ("Bản cài riêng" if managed else "Chạy từ mã nguồn")
    )
    label(str(root))

    grid = tk.Frame(box, bg="white")
    grid.pack(fill="x", pady=5)
    for column in range(2):
        grid.columnconfigure(column, weight=1, uniform="pair")
    count = 0

    def command(name, fn, enabled=True):
        nonlocal count

        def invoke():
            try:
                fn()
            except Exception as e:
                messagebox.showerror(
                    "Không thể thực hiện", str(e), parent=box if box.winfo_exists() else w.root
                )

        b = w.button(grid, name, invoke, count == 0)
        b.grid(row=count // 2, column=count % 2, padx=3, pady=3, sticky="ew")
        count += 1
        if not enabled:
            b.configure(state="disabled")

    def confirm(text):
        return messagebox.askokcancel("Xác nhận bảo trì", text, parent=box)

    def complete(result):
        message, exit_after = result
        if message:
            messagebox.showinfo("Photo Master", message, parent=w.root)
        if exit_after:
            w.shutdown()

    def run(fn, exit_after=True):
        box.destroy()

        def task(job):
            with setup_lock():
                m.ensure_closed()
                return fn(), exit_after

        w.run_job("Đang bảo trì ứng dụng…", task, complete)

    def create():
        parent = filedialog.askdirectory(
            parent=box, title="Chọn thư mục cha của bản cài riêng", mustexist=True
        )
        if not parent:
            return
        dest = Path(parent) / "PhotoMaster"
        if not confirm(
            f"Cài Photo Master vào thư mục trống và mở Setup tại đó?\n\n{dest}\n\nBản nguồn hiện tại vẫn được giữ."
        ):
            return

        def copy():
            if dest.is_symlink() or (dest.exists() and dest.resolve() != dest.absolute()):
                raise ValueError("Không cài vào liên kết.")
            m.install(root, dest)
            subprocess.Popen(
                [
                    getattr(sys, "_base_executable", sys.executable),
                    "-I",
                    str(dest / "tools/setup_environment.py"),
                    "Standalone",
                    "--wizard",
                ],
                cwd=dest,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return (
                f"Đã chép mã nguồn tới {dest}. Dùng cửa sổ mới để cài thư viện và chọn nơi cài Bridge."
            )

        run(copy)

    def verify():
        def check():
            files = m.snapshot(root)
            notes = f"Khớp {len(files) - 1} tệp của bản {__version__}."
            folder = bridge.configured()
            return (
                notes
                + "\nBridge "
                + (
                    "chưa được chọn."
                    if not folder
                    else "khớp bản đi kèm."
                    if bridge.identical(folder)
                    else "khác bản đi kèm."
                )
            )

        run(check, False)

    def change(back=False):
        path = (
            root / m.BACKUP
            if back
            else filedialog.askopenfilename(
                parent=box, title="Chọn ZIP mã nguồn Photo Master", filetypes=[("Photo Master", "*.zip")]
            )
        )
        if not path:
            return
        box.destroy()

        def task(job):
            files = m.read_zip(path)
            ver = m.inventory(files[m.INDEX])["version"]
            if not back and m.version(ver) <= m.version(__version__):
                raise ValueError("Cần gói nguồn có phiên bản mới hơn.")
            if not job.ask(
                "Xác nhận bảo trì",
                f"{__version__}  →  {ver}\n{root}\n\nChỉ dùng ZIP tin cậy. Đóng app và Photoshop. Giữ một bản trước để quay lại.",
            ):
                return None, False
            folder = bridge.configured()
            sync = (
                folder
                and folder != bridge.SOURCE.resolve()
                and any(
                    files["PhotoMasterBridge/" + name] != (folder / name).read_bytes()
                    for name in bridge.FILES
                )
                and job.ask(
                    "Cập nhật Bridge", f"Đồng bộ Bridge tại {folder}?\nChọn Hủy để chỉ cập nhật app."
                )
            )
            job.stage("Đang sao lưu và cập nhật mã nguồn…")
            with setup_lock():
                m.ensure_closed()
                m.update(root, files, back)
                text = f"Đã chuyển sang {ver}. Mở lại Setup.cmd để kiểm tra thư viện."
                if sync:
                    try:
                        job.stage("Đang sao lưu và đồng bộ Bridge…")
                        backup = bridge.install(folder, update=True, elevate=job.elevate)
                        text += "\nĐã đồng bộ Bridge."
                        if backup:
                            text += "\nSao lưu tại " + str(backup)
                    except Exception as e:
                        from .setup_jobs import log

                        log(e)
                        text += (
                            "\nBridge chưa cập nhật. Mở Setup → Kết nối Photoshop → Cài / cập nhật.\n"
                            + str(e)
                        )
                return text, True

        w.run_job("Đang đọc và kiểm tra ZIP…", task, complete)

    def repair():
        if not confirm(
            "Tạo lại .venv và kiểm tra thư viện? Cần Internet. Môi trường cũ được giữ trong .venv-old-…"
        ):
            return
        box.destroy()
        w.start(False, repair=True)

    def env_message(old, recycle):
        if old is None:
            return ""
        if recycle:
            try:
                m.recycle_backup(root, old)
                return "\nĐã chuyển môi trường vào Thùng rác."
            except Exception:
                pass
        return f"\nMôi trường dự phòng tại {old}"

    recycle_var = tk.BooleanVar(master=box, value=False)
    tk.Checkbutton(
        box,
        variable=recycle_var,
        text="Khi gỡ hoặc tách, chuyển .venv đã xác nhận vào Thùng rác",
        bg="white",
        font=("Segoe UI", 10),
    ).pack(anchor="w")

    def remove_app():
        recycle = recycle_var.get()
        if not confirm(
            f"Gỡ bản cài riêng tại {root}?\n\nChỉ gỡ tệp khớp biên nhận. Giữ tệp đã sửa, dữ liệu, bản sao, cấu hình và Bridge. Môi trường riêng sẽ được tách theo tùy chọn đã chọn."
        ):
            return

        def remove():
            kept, old = m.uninstall(root)
            return f"Đã gỡ mã ứng dụng. Giữ {len(kept)} tệp đã sửa cùng dữ liệu riêng." + env_message(
                old, recycle
            )

        run(remove)

    def remove_env():
        recycle = recycle_var.get()
        desc = "chuyển .venv vào Thùng rác" if recycle else "giữ bản sao .venv-old-…"
        if confirm(f"Tách môi trường và {desc}? Lần mở sau cần cài lại thư viện."):
            run(lambda: "Đã tách môi trường." + env_message(m.detach_env(root), recycle))

    def remove_bridge():
        folder = registered
        if folder and confirm(
            f"Đã Unload plugin trong UXP Developer Tool?\nGỡ 5 tệp Bridge tại {folder} và giữ bản sao trong dữ liệu Photo Master?\nCác bản Photo Master khác có thể đang dùng chung plugin."
        ):

            def drop():
                backup = m.detach_bridge(folder)
                cfg.BRIDGE.unlink(missing_ok=True)
                return "Đã gỡ Bridge. Bản sao tại " + str(backup)

            run(drop)

    command("Cài vào thư mục riêng…", create)
    command("Kiểm tra tệp và Bridge", verify)
    command("Cập nhật từ ZIP…", change)
    command("Quay lại phiên bản trước", lambda: change(True), can_rollback)
    command("Sửa môi trường Python", repair)
    command(
        "Cài hoặc cập nhật Bridge…",
        lambda: (box.destroy(), w.mode.set("Photoshop"), w.refresh()),
    )
    command("Gỡ Bridge đã cài riêng", remove_bridge, registered is not None)
    command("Tách môi trường .venv", remove_env, has_env)
    command("Mở thư mục ứng dụng", lambda: w.locate(cfg.APP_PS))
    command("Gỡ bản cài riêng", remove_app, managed)
    label("Đóng cả hai chế độ trước khi bảo trì. Bản chạy trực tiếp luôn giữ mã nguồn.")
    w.button(box, "Đóng", box.destroy).pack(anchor="e", pady=4)
