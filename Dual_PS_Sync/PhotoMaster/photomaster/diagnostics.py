"""Error reporting for both desktop modes."""

import time
import traceback

from photomaster.runtime import _stop_requested
from photomaster.paths import LOG_DIR


def _log_error(tag, error):
    try:
        LOG_DIR.mkdir(exist_ok=True, parents=True)
        with open(LOG_DIR / "photomaster_errors.log", "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {tag}: {error}\n")
    except Exception:
        pass


def _show_worker_error(app, title, error):
    from PySide6.QtWidgets import QMessageBox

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


STARTUP_LOG = LOG_DIR / "photomaster_startup.log"


def _write_startup_error(error):
    from PySide6.QtWidgets import QMessageBox

    try:
        LOG_DIR.mkdir(exist_ok=True, parents=True)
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
