"""Prepare CAF selections in output coordinates for the existing UXP render."""

from pathlib import Path
import math
import uuid
from PIL import Image
from photomaster.core.framing import transform_frame
from .core import plan_frame, options, extract


def prepare(ps, cfg, data, tmp, stop):
    if stop():
        raise InterruptedError()
    size = cfg["sourceW"], cfg["sourceH"]
    w, h = cfg["spec"]["w"], cfg["spec"]["h"]
    # Match calc_eye_transform in the Bridge, including JS rounding and angle sign.
    lm = dict(
        face_count=1,
        lx=cfg["leftEyeX"] * size[0],
        rx=cfg["rightEyeX"] * size[0],
        ly=cfg["leftEyeY"] * size[1],
        ry=cfg["rightEyeY"] * size[1],
    )
    params = dict(
        spec=cfg["spec"],
        final_rot_deg=-cfg["rotation"],
        final_dx_norm=cfg["shift"],
        final_dist_pc=math.floor(w * cfg["eyeDist_pc"] + 0.5) / w,
        final_eye_y_pc=math.floor(h * cfg["eyeY_pc"] + 0.5) / h,
    )
    missing = transform_frame(Image.new("L", size, 0), size, lm, params, 255)
    if not missing.getbbox():
        return
    alpha = None
    if cfg.get("maskPath"):
        source = Image.frombytes("L", size, Path(cfg["maskPath"]).read_bytes())
        alpha = transform_frame(source, size, lm, params, 0)
    opt = options(data)
    plan = plan_frame(missing, opt, alpha)
    if plan is None:
        return
    if not cfg["srgb"]:
        raise ValueError("Bật sRGB trước khi dùng CAF trong Photoshop.")
    if stop():
        raise InterruptedError()
    root = Path(tmp)
    if opt["engine"] == "photoshop":
        selection = root / "caf.raw"
        selection.write_bytes(plan.generation.tobytes())
        cfg["cafSelection"] = str(selection)
    else:
        # Local engines need exactly one RGB proof of the adjusted Photoshop composite.
        proof = root / "caf.png"
        ps.run_pipeline(
            "caf_" + uuid.uuid4().hex,
            ["PORTRAIT"],
            dict(cfg, previewPath=str(proof), caf=False),
            timeout=180,
        )
        if stop():
            raise InterruptedError()
        with Image.open(proof) as im:
            patch = extract(im.convert("RGB"), plan, opt["engine"], stop)
        rgb = root / "patch.rgb"
        rgb.write_bytes(patch.convert("RGB").tobytes())
        cfg["cafPatch"] = str(rgb)
    blend = root / "blend.raw"
    blend.write_bytes(plan.blend.tobytes())
    cfg["cafBlend"] = str(blend)
