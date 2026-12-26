"""One small analysis frame per portrait. Masks use source coordinates."""

from dataclasses import dataclass
import hashlib
import math
import os
import threading
import tempfile
import urllib.request

import cv2
import numpy as np
from PIL import Image
from photomaster.paths import USER_DIR
from photomaster.runtime import _stop_requested

URL = "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/1/selfie_multiclass_256x256.tflite"
SHA = "c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0"
LABELS = ["background", "hair", "body-skin", "face-skin", "clothes", "others"]
NAMES = {
    "clothes": "Trang phục",
    "hair": "Tóc",
    "face": "Mặt",
    "neck": "Cổ",
    "left": "Vai bên trái ảnh",
    "right": "Vai bên phải ảnh",
    "background": "Nền",
    "protect": "Bảo vệ đầu và cổ",
}
_lock = threading.Lock()
_models = None


def checkpoint():
    if _stop_requested():
        raise InterruptedError()


def model_data():
    dest = USER_DIR / "models" / URL.split("/")[-1]
    if dest.is_file():
        data = dest.read_bytes()
        if hashlib.sha256(data).hexdigest() == SHA:
            return data
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
            temp = f.name
            with urllib.request.urlopen(URL, timeout=25) as response:
                while True:
                    checkpoint()
                    chunk = response.read(262144)
                    if not chunk:
                        break
                    f.write(chunk)
                    if f.tell() > 20 * 1024**2:
                        raise ValueError("Tệp mô hình quá lớn.")
        from pathlib import Path

        data = Path(temp).read_bytes()
        if hashlib.sha256(data).hexdigest() != SHA:
            raise ValueError("Tệp mô hình bị lỗi.")
        os.replace(temp, dest)
        return data
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def prepare_models():
    global _models
    import mediapipe as mp

    with _lock:
        if _models is None:
            checkpoint()
            v = mp.tasks.vision
            options = v.ImageSegmenterOptions(
                base_options=mp.tasks.BaseOptions(model_asset_buffer=model_data()),
                output_confidence_masks=True,
            )
            parser = v.ImageSegmenter.create_from_options(options)
            try:
                if list(parser.labels) != LABELS:
                    raise ValueError("Sai nhãn mô hình phân vùng.")
                pose = mp.solutions.pose.Pose(static_image_mode=True, model_complexity=1)
            except Exception:
                parser.close()
                raise
            _models = parser, pose
        return _models


def close_models():
    global _models
    with _lock:
        if _models:
            for model in _models:
                model.close()
            _models = None


@dataclass
class Regions:
    masks: dict
    warnings: list
    shoulders: tuple
    confidence: float

    def mask(self, name, size):
        result = Image.fromarray(self.masks[name])
        if result.size != size:
            result = result.resize(size, Image.Resampling.BILINEAR)
        return result


def check_face(lm):
    if not lm:
        raise ValueError("Không tìm thấy khuôn mặt.")
    if lm["face_count"] != 1:
        raise ValueError("Có nhiều khuôn mặt.")


def analyze(rgb, lm):
    import mediapipe as mp

    check_face(lm)
    parser, pose = prepare_models()
    with _lock:
        checkpoint()
        result = parser.segment(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        )
        probs = np.stack([m.numpy_view() for m in result.confidence_masks])
        checkpoint()
        found = pose.process(rgb).pose_landmarks
        points = (
            tuple(
                (found.landmark[i].x, found.landmark[i].y, found.landmark[i].visibility)
                for i in (11, 12)
            )
            if found
            else ()
        )
    return derive(probs, lm, points)


def derive(probs, lm, points):
    check_face(lm)
    _, h, w = probs.shape
    label = probs.argmax(0)
    y, x = np.ogrid[:h, :w]
    cx = (lm["lx"] + lm["rx"]) / 2
    cy = (lm["ly"] + lm["ry"]) / 2
    chin = lm["chin_y"]
    span = math.hypot(lm["rx"] - lm["lx"], lm["ry"] - lm["ly"])
    if span < 8 or chin <= cy:
        raise ValueError("Mốc mặt không rõ.")

    def alpha(binary):
        return binary.astype(np.uint8) * 255

    def part(i):
        return np.where(label == i, np.clip(probs[i] * 255, 0, 255), 0).astype(np.uint8)

    warnings = []
    if not (0 < cx < w and 0 < cy < chin < h) or (label == 3).sum() < span**2 * 0.32:
        warnings.append("Không xác định rõ mặt hoặc cằm")
    if chin + span * 0.48 >= h:
        warnings.append("Khung ảnh thiếu phần thân")
    head = ((x - cx) / (span * 1.28)) ** 2 + ((y - cy) / (1.06 * (chin - cy))) ** 2 <= 1
    neck = (
        (label == 2) & (abs(x - cx) < span * 0.95) & (y > chin - 0.32 * span) & (y < chin + 1.18 * span)
    )
    guard = head | (label == 1) | (label == 3) | neck
    guard = cv2.dilate(alpha(guard), np.ones((5, 5), np.uint8))
    cloth = (label == 4) & (guard == 0) & (y > cy + 0.5 * span)
    confidence = float(probs[4][cloth].mean()) if cloth.any() else 0
    if cloth.sum() < max(0.01 * w * h, 0.4 * span**2) or confidence < 0.68:
        warnings.append("Trang phục không rõ")
    masks = dict(
        background=part(0),
        hair=part(1),
        face=part(3),
        neck=alpha(neck),
        protect=guard,
        clothes=np.where(cloth, part(4), 0).astype(np.uint8),
    )
    pts = tuple(sorted((a * w, b * h, c) for a, b, c in points))
    if (
        len(pts) != 2
        or any(not (0 <= a < w and cy < b < h and c >= 0.55) for a, b, c in pts)
        or not (pts[0][0] < cx < pts[1][0])
        or pts[1][0] - pts[0][0] < 1.5 * span
    ):
        warnings.append("Thiếu mốc vai hoặc vai ngoài khung")
        pts = ()
    for i, key in enumerate(("left", "right")):
        region = np.zeros_like(guard)
        if pts:
            a, b, _ = pts[i]
            side = (x < cx) if i == 0 else (x >= cx)
            zone = side & (((x - a) / (span * 1.35)) ** 2 + ((y - b) / span) ** 2 < 1)
            region = np.where(zone, masks["clothes"], 0).astype(np.uint8)
            if np.count_nonzero(region) < 0.10 * span**2:
                warnings.append("Không rõ " + NAMES[key].lower())
        masks[key] = region
    return Regions(masks, warnings, pts, confidence)
