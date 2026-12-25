"""Process-level cancellation and private temporary workspace."""

import tempfile
import threading
from functools import lru_cache
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
_APP_CLOSING = threading.Event()
_CANCEL_RUN = threading.Event()


def _stop_requested():
    return _APP_CLOSING.is_set() or _CANCEL_RUN.is_set()


@lru_cache(maxsize=1)
def workspace():
    return tempfile.TemporaryDirectory(prefix="PhotoMaster-")


def data_dir():
    return Path(workspace().name)


def window_title(local):
    return "PHOTO MASTER LOCAL" if local else "PHOTO MASTER"
