"""Common entry point for development, Windows shortcuts and the frozen app."""

import argparse
import multiprocessing
import sys
from photomaster.paths import FROZEN


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="PhotoMaster")
    modes = parser.add_mutually_exclusive_group()
    for option in ("standalone", "photoshop", "setup", "self-test", "wait-shift-f2"):
        modes.add_argument("--" + option, action="store_const", dest="mode", const=option)
    return parser.parse_args(argv).mode


def resolve_mode(mode, frozen, ps_running):
    if mode:
        return mode
    # UXP openPath launches the executable without command-line arguments.
    return "photoshop" if frozen and ps_running() else "standalone"


def running():
    from photomaster.photoshop.windows_host import _is_photoshop_running

    return _is_photoshop_running()


def main(argv=None):
    mode = resolve_mode(parse_args(argv), FROZEN, running)
    if mode == "wait-shift-f2":
        from photomaster.photoshop.hotkeys import wait_for_reopen

        return wait_for_reopen()
    if mode == "self-test":
        from photomaster.self_check import check

        return check()
    if mode == "setup":
        from tools.setup_window import show

        show("Standalone")
        return 0
    from photomaster.bootstrap import main as run

    result = run(local=mode == "standalone")
    if mode == "photoshop" and result == 0 and sys.platform == "win32":
        from photomaster.photoshop.hotkeys import after_close

        after_close()
    return result


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if FROZEN:
        import os

        for stream in ("stdout", "stderr"):
            if getattr(sys, stream) is None:
                setattr(sys, stream, open(os.devnull, "w", encoding="utf-8"))
    try:
        sys.exit(main())
    except Exception:
        if FROZEN:
            import traceback
            import ctypes
            from photomaster.paths import LOG_DIR

            details = traceback.format_exc()
            try:
                LOG_DIR.mkdir(parents=True, exist_ok=True)
                log = LOG_DIR / "launcher.log"
                log.write_text(details, encoding="utf-8")
                details = str(log)
            except OSError:
                pass
            ctypes.windll.user32.MessageBoxW(None, details, "Photo Master", 16)
        raise
