"""Per-run processing policy and append-only review report. Never move original files."""

import csv
import json
import time
import uuid
from pathlib import Path
from PIL import Image
from . import body_regions as body
from .portrait_tools import Recipe, build, load_garment, plan_edits
from .portrait_rules import load_rules, revision
from .framing import transform_frame
from .face_analysis import auto_rotation


class ReviewRequired(ValueError):
    pass


class BatchRegions:
    def __init__(self, data):
        self.data = {k: data[k] for k in ("save_regions", "auto_level", "manual_rot_override")}
        self.strict = data.get("strict_regions", False)
        self.recipe = data.get("recipe", Recipe())
        self.garment = load_garment(self.recipe.garment)
        self.rules = load_rules() if self.recipe.active else None
        self.sample = data.get("_sample")
        self.review = []
        self.folder = Path(data["save_dir"]) / (
            "PM_" + time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        )
        self.folder.mkdir(parents=True)
        if self.rules:
            (self.folder / "PortraitRules.json").write_text(
                json.dumps(self.rules, indent=2), encoding="utf-8"
            )
        self.report = self.folder / "Ket_qua.csv"
        with self.report.open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerow(
                [
                    "STT",
                    "Ảnh gốc",
                    "Kết quả",
                    "Lý do",
                    "Điểm áo",
                    "Thư mục mask",
                    "JPEG",
                    "Quy tắc",
                    "Mục tiêu",
                ]
            )
        self.error = ""
        self.index = 0
        self.done = self.total = 0

    def start(self, index, path):
        self.index = index
        self.path = str(Path(path).resolve())
        self.score = ""
        self.mask_dir = ""
        self.targets = ""

    def record(self, error="", output=""):
        self.done += 1
        if error:
            self.review.append((self.path, str(error)))
        if self.error:
            return
        try:
            with self.report.open("a", encoding="utf-8", newline="") as f:
                reason = str(error)
                if reason.lstrip().startswith(("=", "+", "-", "@")):
                    reason = "'" + reason
                csv.writer(f).writerow(
                    [
                        self.index,
                        self.path,
                        "Kiểm tra" if error else "Đã xuất",
                        reason,
                        self.score,
                        self.mask_dir,
                        str(output),
                        revision(self.rules) if self.rules else "",
                        self.targets,
                    ]
                )
        except OSError as exc:
            self.error = str(exc)

    def process(self, src, small, lm, params, photoshop=False, identity=None):
        regions = (
            self.sample[1]
            if self.sample and not photoshop and self.sample[0] == identity
            else body.analyze(small, lm)
        )
        self.regions = regions
        self.score = round(regions.confidence, 3)
        if self.data["save_regions"]:
            folder = self.folder / f"{self.index:05d}"
            folder.mkdir()
            self.mask_dir = str(folder)
            for name in body.NAMES:
                body.checkpoint()
                regions.mask(name, src.size).save(folder / (name + ".png"), compress_level=1)
            # Geometric holes belong to the output canvas, not the original.
            p = params.copy()
            if self.data["auto_level"] and not self.data["manual_rot_override"]:
                p["final_rot_deg"] = -auto_rotation(lm)
            elif photoshop:
                p["final_rot_deg"] *= -1
            gap = transform_frame(Image.new("L", src.size, 0), small.shape[1::-1], lm, p, 255)
            gap.save(folder / "missing_output.png", compress_level=1)
        if self.strict and regions.warnings:
            raise ReviewRequired(" · ".join(regions.warnings))
        if not self.recipe.active:
            return None
        plan = plan_edits(src, regions, lm, self.recipe, self.rules)
        self.targets = " · ".join(plan.reasons)
        return build(
            src, (self.path,), regions, lm, self.recipe, self.garment, plan=plan, photoshop=photoshop
        )


def begin_batch(data):
    if not data.get("auto_regions"):
        return None
    if data.get("recipe", Recipe()).active and not data.get("srgb", True):
        raise ValueError("Bật sRGB để dùng các lớp tự động trong Photoshop.")
    try:
        body.prepare_models()
    except InterruptedError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"Chưa tải được mô hình phân vùng. Kiểm tra Internet hoặc tắt Tự phân vùng. {exc}"
        ) from exc
    return BatchRegions(data)
