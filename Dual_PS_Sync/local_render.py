"""Xuất ảnh độc lập. Tọa độ mắt tính trên ảnh xem trước chưa xoay."""
import math
import os
import uuid
from pathlib import Path
from PIL import Image, ImageOps

def read_rgb(path):
    with Image.open(path) as src:
        return ImageOps.exif_transpose(src).convert("RGB")

def transform_frame(src, preview_size, lm, p, color):
    if not lm or lm["face_count"] != 1:
        raise ValueError("Ảnh cần đúng một khuôn mặt")
    w, h = p["spec"]["w"], p["spec"]["h"]
    if min(w,h) < 1 or max(w,h) > 16000 or w*h > 24000000:
        raise ValueError("Khung quá nhỏ hoặc vượt 16.000 px mỗi cạnh / 24 MP")
    pw, ph = preview_size
    span = math.hypot(lm["rx"]-lm["lx"], lm["ry"]-lm["ly"])
    if span < 8:
        raise ValueError("Khoảng cách hai mắt quá nhỏ để căn chính xác")
    scale = span / (p["final_dist_pc"] * w)
    theta = math.radians(p["final_rot_deg"])
    a, b = scale*math.cos(theta), scale*math.sin(theta)
    x, y = w*(.5+p["final_dx_norm"]), h*p["final_eye_y_pc"]
    mx, my = (lm["lx"]+lm["rx"])/2, (lm["ly"]+lm["ry"])/2
    sx, sy = src.width/pw, src.height/ph
    inverse = (sx*a,sx*b,sx*(mx-a*x-b*y),-sy*b,sy*a,sy*(my+b*x-a*y))
    return src.transform((w,h), Image.Transform.AFFINE, inverse,
                        resample=Image.Resampling.BICUBIC, fillcolor=color)


def render(src, preview_size, lm, p, color, mask_fn=None):
    out = transform_frame(src, preview_size, lm, p, color)
    contrast = max(.2,1+p["final_contrast"]/100)
    bright = p["final_bright"]*1.2
    if bright or contrast != 1:
        lut = [max(0,min(255,int((v-127.5)*contrast+127.5+bright))) for v in range(256)]
        out = out.point(lut*3)
    if mask_fn:
        alpha = mask_fn(out)
        out = Image.composite(out,Image.new("RGB",out.size,color),alpha)
    return out

def save_jpeg(image, folder, path, dpi, stopped):
    folder = Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder / (Path(path).stem + "_PM_" + uuid.uuid4().hex[:12] + ".jpg")
    temp = dest.with_suffix(".part")
    try:
        image.save(temp,format="JPEG",quality=98,subsampling=0,dpi=(dpi,dpi))
        if stopped():
            raise InterruptedError()
        os.rename(temp,dest)
        return dest
    finally:
        temp.unlink(missing_ok=True)
