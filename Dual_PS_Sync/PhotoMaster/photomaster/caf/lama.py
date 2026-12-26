"""Optional Carve/LaMa-ONNX big-lama FP32. No downloads during inference."""

from functools import lru_cache
import hashlib
import os
from pathlib import Path
import threading
import urllib.request
import uuid
import numpy as np
import cv2
from PIL import Image
from photomaster.paths import USER_DIR
from photomaster.core.resources import compact

PATH = USER_DIR / "models" / "lama_fp32.onnx"
URL = "https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx"
SHA = "1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6"
LOCK = threading.RLock()


def verify(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for part in iter(lambda: f.read(524288), b""):
            digest.update(part)
    if digest.hexdigest() != SHA:
        raise ValueError("Big-LaMa không khớp SHA-256. Hãy tải lại.")


def install():
    from photomaster.core.matting import ensure_runtime

    ensure_runtime()
    PATH.parent.mkdir(parents=True, exist_ok=True)
    if PATH.is_file():
        try:
            verify(PATH)
            return
        except ValueError:
            pass
    tmp = PATH.with_suffix("." + uuid.uuid4().hex + ".part")
    try:
        with urllib.request.urlopen(URL, timeout=80) as response, tmp.open("xb") as out:
            while chunk := response.read(524288):
                out.write(chunk)
                if out.tell() > 220 * 1024**2:
                    raise ValueError("Tệp tải quá lớn.")
        verify(tmp)
        with LOCK:
            os.replace(tmp, PATH)
            session.cache_clear()
    finally:
        tmp.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def session():
    if not PATH.is_file():
        raise ValueError("Chọn Big-LaMa cạnh Tự bù mép CAF rồi bấm Tải LaMa.")
    verify(PATH)
    import onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2 if compact() else min(5, os.cpu_count() or 2)
    opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(PATH), opt, providers=["CPUExecutionProvider"])


def predict(image, mask, stop):
    scale = 512 / max(image.size)
    w, h = [max(1, round(n * scale)) for n in image.size]
    x, y = (512 - w) // 2, (512 - h) // 2
    rgb = np.asarray(image.resize((w, h), Image.Resampling.LANCZOS))
    m = cv2.resize(np.asarray(mask), (w, h), interpolation=cv2.INTER_AREA) > 0
    if m.all():
        raise ValueError("Vùng ảnh gốc quá nhỏ cho Big-LaMa.")
    pad = ((y, 512 - h - y), (x, 512 - w - x))
    rgb = np.pad(rgb, (*pad, (0, 0)), mode="reflect")
    m = np.pad(m, pad, mode="reflect")
    tensor = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], np.float32) / 255.0
    with LOCK:
        if stop():
            raise InterruptedError()
        model = session()
        out = model.run(None, {"image": tensor, "mask": m[None, None].astype(np.float32)})[0]
    if stop():
        raise InterruptedError()
    if out.shape != (1, 3, 512, 512) or not np.isfinite(out).all():
        raise ValueError("Kết quả LaMa không hợp lệ.")
    data = out[0, :, y : y + h, x : x + w].transpose(1, 2, 0)
    return Image.fromarray(np.rint(np.clip(data, 0, 255)).astype(np.uint8)).resize(
        image.size, Image.Resampling.LANCZOS
    )
