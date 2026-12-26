"""Run under a detected CPython. Only the private project venv receives packages."""

import contextlib
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import venv

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import installation as config

ROOT, ENV, PY = config.ROOT, config.ENV, config.PY
REQ = ROOT / "requirements.txt"
CHECK = """
import importlib.metadata as md, pathlib, sys
from pip._vendor.packaging.requirements import Requirement
for line in pathlib.Path(sys.argv[1]).read_text(encoding='utf-8').splitlines():
    if not line.strip() or line.startswith('#'):
        continue
    r = Requirement(line)
    if not r.marker or r.marker.evaluate():
        if md.version(r.name) not in r.specifier:
            raise RuntimeError(line)
import importlib.util
for mod in ('cv2','numpy','PIL','PySide6','mediapipe','win32api','win32gui','win32event','google.protobuf','absl','flatbuffers','matplotlib','sounddevice','shiboken6'):
    if not importlib.util.find_spec(mod):
        raise ImportError(mod)
"""
SMOKE = """import win32gui, win32api, win32event, cv2, mediapipe, numpy
from PIL import Image, ImageCms
from PySide6 import QtWidgets
assert hasattr(mediapipe, 'solutions')
"""


@contextlib.contextmanager
def setup_lock():
    import msvcrt

    with (ROOT / ".setup.lock").open("a+b") as handle:
        deadline = time.monotonic() + 6
        handle.seek(0)
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Một phiên Setup khác đang chạy. Đóng phiên đó rồi thử lại.")
                time.sleep(0.5)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def command(*args, quiet=False):
    return (
        subprocess.run(
            [str(PY), "-I", *args],
            cwd=ROOT,
            check=not quiet,
            capture_output=quiet,
            timeout=900 if "install" in args else 120 if "ensurepip" in args else 45,
        ).returncode
        == 0
    )


def prepare(ready_only=False):
    if ENV.is_symlink() or (ENV.exists() and not (ENV / "pyvenv.cfg").is_file()):
        raise RuntimeError("Move the existing non-venv .venv folder before setup")
    if (
        config.moved()
        or not PY.exists()
        or not command(
            "-c",
            "import sys,sysconfig;sys.exit(sys.prefix==sys.base_prefix or not (3,10)<=sys.version_info[:2]<=(3,12) or sysconfig.get_platform()!='win-amd64')",
            quiet=True,
        )
    ):
        if ready_only:
            raise SystemExit(2)
        if ENV.exists():
            ENV.rename(ROOT / (".venv-old-" + str(time.time_ns())))
        print("Creating .venv ...", flush=True)
        venv.EnvBuilder(with_pip=False).create(ENV)
    if not command("-c", "import pip", quiet=True):
        if ready_only:
            raise SystemExit(2)
        command("-m", "ensurepip", "--upgrade")
    if not command("-c", CHECK, str(REQ), quiet=True) or not command("-m", "pip", "check", quiet=True):
        if ready_only:
            raise SystemExit(2)
        print("Installing missing dependencies in .venv ...", flush=True)
        command(
            "-m",
            "pip",
            "--disable-pip-version-check",
            "install",
            "--only-binary=:all:",
            "--progress-bar",
            "off",
            "--timeout",
            "30",
            "--retries",
            "2",
            "-r",
            str(REQ),
        )
        command("-m", "pip", "check")
        command("-c", CHECK, str(REQ))
        command("-c", SMOKE)


def run_app(mode):
    flag = {"Standalone": "--standalone", "Photoshop": "--photoshop"}[mode]
    if config.FROZEN:
        args = [sys.executable, flag]
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    else:
        args = [str(PY.with_name("pythonw.exe")), str(ROOT / "main.py"), flag]
        env = dict(os.environ, PM_ENV_READY=str(ENV))
    subprocess.Popen(
        args,
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def launch(mode, ready_only=False, action="launch"):
    if mode not in ("Standalone", "Photoshop"):
        raise ValueError(mode)
    if action == "launch" and ready_only and mode == "Photoshop" and not config.bridge_ready():
        raise SystemExit(2)
    if action == "wizard":
        from tools.setup_window import show

        show(mode)
        return
    with setup_lock():
        if action == "repair":
            from tools.maintenance import ensure_closed

            ensure_closed()
            if (
                ENV.is_symlink()
                or ENV.resolve() != ENV
                or (ENV.exists() and not (ENV / "pyvenv.cfg").is_file())
            ):
                raise RuntimeError("Invalid environment folder")
            old = ROOT / (".venv-old-" + str(time.time_ns()))
            if ENV.exists():
                ENV.rename(old)
            try:
                prepare(False)
                command("-c", SMOKE)
                config.remember(config.LOCATION)
            except BaseException:
                if ENV.exists():
                    ENV.rename(ROOT / (".venv-failed-" + str(time.time_ns())))
                if old.exists():
                    old.rename(ENV)
                raise
            return
        prepare(ready_only)
        if not ready_only:
            config.remember(config.LOCATION)
    if action == "launch":
        run_app(mode)


if __name__ == "__main__":
    try:
        action = "wizard" if "--wizard" in sys.argv else "check" if "--check" in sys.argv else "launch"
        launch(sys.argv[1], "--ready-only" in sys.argv, "repair" if "--repair" in sys.argv else action)
    except (subprocess.TimeoutExpired, TimeoutError) as error:
        print(
            "SETUP_TIMEOUT "
            + (
                str(error)
                if isinstance(error, TimeoutError)
                else f"Bước cài đặt vượt {error.timeout} giây. Kiểm tra kết nối và Nhật ký."
            ),
            flush=True,
        )
        sys.exit(3)
    except Exception:
        traceback.print_exc()
        with (ROOT / "setup.log").open("a", encoding="utf-8") as log:
            traceback.print_exc(file=log)
        sys.exit(1)
