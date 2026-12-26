"""Shared landmark inference and lazily loaded segmentation models."""

import math
import threading

import cv2
import mediapipe as mp
import numpy as np

from photomaster.runtime import _stop_requested


def _downscale_preview_frame(rgb, max_side=640):
    h, w = rgb.shape[:2]
    m = max(h, w)
    if m <= max_side:
        return rgb.copy()
    scale = max_side / float(m)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA)


_MP_LOCK = threading.Lock()
_MP_FACE_MESH = None
_MP_SEGMENTER = None


def _get_face_mesh():
    global _MP_FACE_MESH
    if _MP_FACE_MESH is None:
        _MP_FACE_MESH = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=2,
            refine_landmarks=True,
        )
    return _MP_FACE_MESH


def _get_segmenter():
    global _MP_SEGMENTER
    if _MP_SEGMENTER is None:
        _MP_SEGMENTER = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
    return _MP_SEGMENTER


_QUICK_SEGMENTER = None


def _quick_segment(rgb):
    global _QUICK_SEGMENTER
    with _MP_LOCK:
        if _stop_requested():
            raise InterruptedError()
        if _QUICK_SEGMENTER is None:
            _QUICK_SEGMENTER = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=0)
        mask = _QUICK_SEGMENTER.process(rgb).segmentation_mask
        if mask is None:
            raise ValueError("MediaPipe không trả về mặt nạ")
        return mask.copy()


def _close_mediapipe_models():
    from .body_regions import close_models

    close_models()
    with _MP_LOCK:
        _close_models_locked()


def _close_models_locked():
    global _MP_FACE_MESH, _MP_SEGMENTER, _QUICK_SEGMENTER
    for model in (_MP_FACE_MESH, _MP_SEGMENTER, _QUICK_SEGMENTER):
        try:
            if model is not None:
                model.close()
        except Exception:
            pass
    _MP_FACE_MESH = None
    _MP_SEGMENTER = None
    _QUICK_SEGMENTER = None


def compute_eye_tilt_deg(lm_data):
    """Tính góc nghiêng trục 2 mắt (độ) từ dữ liệu landmark."""
    if not lm_data:
        return 0.0
    dx = float(lm_data["rx"]) - float(lm_data["lx"])
    dy = float(lm_data["ry"]) - float(lm_data["ly"])
    if abs(dx) < 1e-5 and abs(dy) < 1e-5:
        return 0.0
    return math.degrees(math.atan2(dy, dx))


def visible_top(mask, cx, cy, span, chin):
    # Require a connected subject through eye level and a stable run, not a stray pixel.
    h, w = mask.shape
    if span < 10 or chin <= cy or not (0 <= int(cx) < w and 0 <= int(cy) < h):
        return None
    _, labels = cv2.connectedComponents((mask > 0.58).astype(np.uint8))
    k = labels[int(cy), int(cx)]
    if not k:
        return None
    left, right = max(0, int(cx - span * 1.25)), min(w, int(cx + span * 1.25))
    widths = (labels[: int(cy), left:right] == k).sum(axis=1)
    # Ignore disconnected specks and a thin line leading into the hair.
    depth = max(3, round(span * 0.12))
    if widths.size < depth:
        return None
    runs = np.lib.stride_tricks.sliding_window_view(widths, depth)
    starts = np.flatnonzero(
        (runs.min(axis=1) > max(2, span * 0.09)) & (np.median(runs, axis=1) > 0.28 * span)
    )
    if not len(starts):
        return None
    top = int(starts[0])
    return top if top > 1 and 0.5 * (chin - cy) < cy - top < 1.95 * (chin - cy) else None


def extract_preview_landmarks(frame_rgb):
    """Phát hiện 1 lần trên ảnh gốc để kéo thanh trượt xem trước mượt không cần chạy lại AI."""
    h, w = frame_rgb.shape[:2]
    with _MP_LOCK:
        if _stop_requested():
            raise InterruptedError("Đã dừng theo yêu cầu.")
        res = _get_face_mesh().process(frame_rgb)
    if not res.multi_face_landmarks:
        return None

    face_count = len(res.multi_face_landmarks)
    flm = res.multi_face_landmarks[0].landmark
    lx, ly = flm[468].x * w, flm[468].y * h
    rx, ry = flm[473].x * w, flm[473].y * h
    if lx > rx:
        lx, rx = rx, lx
        ly, ry = ry, ly

    cy_pt = flm[152].y * h
    eye_mid_y = (ly + ry) * 0.5
    lower_face_h = max(10.0, cy_pt - eye_mid_y)
    top_y = max(0.0, eye_mid_y - lower_face_h * 0.96)

    hair_top = None
    if face_count == 1:
        try:
            hair_top = visible_top(_quick_segment(frame_rgb), (lx + rx) / 2, eye_mid_y, rx - lx, cy_pt)
        except (ValueError, RuntimeError, cv2.error):
            pass
    return {
        "hair_top": hair_top,
        "face_count": face_count,
        "lx": lx,
        "ly": ly,
        "rx": rx,
        "ry": ry,
        "top_y": top_y,
        "chin_y": cy_pt,
    }


def fallback_probability(rgb):
    with _MP_LOCK:
        if _stop_requested():
            raise InterruptedError()
        raw = _get_segmenter().process(rgb).segmentation_mask
        if raw is None:
            raise ValueError("MediaPipe không trả về mặt nạ")
        return raw.copy()


def _guided_filter_gray(guide_gray, src, radius, eps=1e-3):
    ksize = (2 * radius + 1, 2 * radius + 1)
    mean_i = cv2.boxFilter(guide_gray, cv2.CV_32F, ksize)
    mean_p = cv2.boxFilter(src, cv2.CV_32F, ksize)
    mean_ip = cv2.boxFilter(guide_gray * src, cv2.CV_32F, ksize)
    cov_ip = mean_ip - mean_i * mean_p

    mean_ii = cv2.boxFilter(guide_gray * guide_gray, cv2.CV_32F, ksize)
    var_i = mean_ii - mean_i * mean_i

    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize)
    return mean_a * guide_gray + mean_b


def auto_rotation(lm_data):
    tilt_deg = compute_eye_tilt_deg(lm_data)
    if abs(tilt_deg) < 0.25:
        return 0
    return int(np.clip(round(tilt_deg), -15, 15))
