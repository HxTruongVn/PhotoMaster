"""Optional local models, one bounded CPU session. No network in inference or startup."""

import hashlib
from functools import lru_cache
import os
import subprocess
import sys
import threading
import urllib.request
import uuid
import cv2
import numpy as np
from photomaster.paths import USER_DIR, FROZEN
from .resources import compact

MODELS = {
    "modnet": dict(
        url="https://huggingface.co/Xenova/modnet/resolve/main/onnx/model.onnx",
        sha256="07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9",
        file="modnet.onnx",
        license="Apache-2.0",
        source="Xenova/modnet",
    ),
}
LOCK = threading.RLock()


def location():
    return USER_DIR / "models" / MODELS["modnet"]["file"]


def verify(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(262144), b""):
            h.update(chunk)
    if h.hexdigest() != MODELS["modnet"]["sha256"]:
        raise ValueError("MODNet sai SHA256. Hãy tải lại mô hình.")


def ensure_runtime():
    from importlib.util import find_spec

    if not find_spec("onnxruntime"):
        if FROZEN or sys.prefix == sys.base_prefix:
            raise ValueError("Cần ONNX Runtime. Hãy khởi động từ Setup trong .venv.")
        args = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--only-binary=:all:",
            "--disable-pip-version-check",
            "onnxruntime==1.20.1",
            "numpy<2",
        ]
        result = subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=480,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise RuntimeError(result.stdout.decode(errors="replace")[-420:])


def install():
    ensure_runtime()
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            verify(path)
            session()
            return
        except ValueError:
            pass
    tmp = path.with_suffix("." + uuid.uuid4().hex + ".part")
    try:
        with (
            urllib.request.urlopen(MODELS["modnet"]["url"], timeout=45) as response,
            tmp.open("xb") as target,
        ):
            while chunk := response.read(262144):
                target.write(chunk)
                if target.tell() > 32 * 1024**2:
                    raise ValueError("Dung lượng tải MODNet bất thường.")
        verify(tmp)
        with LOCK:
            os.replace(tmp, path)
            session.cache_clear()
            session()
    finally:
        tmp.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def session():
    import onnxruntime as ort

    path = location()
    verify(path)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2 if compact() else min(6, os.cpu_count() or 2)
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = not compact()
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def predict(rgb):
    if not location().is_file():
        raise ValueError("Bấm Tải MODNet trước khi chọn mô hình này.")
    with LOCK:
        model = session()
        inp = model.get_inputs()[0]
        h, w = rgb.shape[:2]
        factor = min(512 / min(h, w), (672 if compact() else 1024) / max(h, w))
        H, W = [
            s if isinstance(s, int) and s > 0 else max(32, round(dim * factor / 32) * 32)
            for s, dim in zip(inp.shape[2:], (h, w))
        ]
        tensor = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1
        alpha = model.run(None, {inp.name: np.ascontiguousarray(tensor.transpose(2, 0, 1)[None])})[
            0
        ].squeeze()
        if alpha.ndim != 2 or not np.isfinite(alpha).all():
            raise ValueError("MODNet trả về mask bất thường.")
        return cv2.resize(np.clip(alpha, 0, 1), (w, h), interpolation=cv2.INTER_LINEAR)
