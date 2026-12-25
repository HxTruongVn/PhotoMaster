"""Decode local files once and retain only display pixels and their color profile."""

from io import BytesIO
from PIL import Image, ImageCms, ImageOps

SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


def read_rgb(path):
    with Image.open(path) as src:
        if src.format == "PSD":
            raise ValueError("Hãy mở PSD/PSB qua Photoshop để lấy đúng các lớp đang hiện.")
        im = ImageOps.exif_transpose(src)
        alpha = None
        if "A" in im.getbands() or "transparency" in im.info:
            rgba = im.convert("RGBA")
            alpha = rgba.getchannel("A")
            im = rgba.convert("RGB")
        profile = src.info.get("icc_profile")
        if im.mode not in ("L", "RGB", "CMYK", "LAB"):
            if im.mode.startswith("I;16"):
                im = im.convert("I").point(lambda x: x * (1 / 257)).convert("L")
            else:
                im = im.convert("RGB")
        if profile:
            try:
                im = ImageCms.profileToProfile(im, BytesIO(profile), SRGB, outputMode="RGB")
            except (ImageCms.PyCMSError, OSError, ValueError) as exc:
                raise ValueError(
                    "Không đọc được hồ sơ màu ICC. Hãy chuyển sang sRGB trong Photoshop."
                ) from exc
        else:
            im = im.convert("RGB")
        if alpha is not None:
            im = Image.composite(im, Image.new("RGB", im.size, "white"), alpha)
        im.info.clear()
        im.info["icc_profile"] = SRGB.tobytes()
        return im
