"""Image reading and atomic standalone JPEG output."""

import os
import uuid
from pathlib import Path

from .image_normalizer import read_rgb as read_rgb, SRGB


def save_jpeg(image, folder, path, dpi, stopped):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (Path(path).stem + "_PM_" + uuid.uuid4().hex[:12] + ".jpg")
    temp = dest.with_suffix(".part")
    try:
        image.save(
            temp, format="JPEG", quality=98, icc_profile=SRGB.tobytes(), subsampling=0, dpi=(dpi, dpi)
        )
        if stopped():
            raise InterruptedError()
        os.rename(temp, dest)
        return dest
    finally:
        temp.unlink(missing_ok=True)


def batch_files(directory, *, photoshop=False):
    """Skip only generated output names, not arbitrary names containing _PM_."""
    import re

    suffixes = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
    if photoshop:
        suffixes.update({".psd", ".psb"})
    else:
        suffixes.update({".bmp", ".webp"})
    return sorted(
        p
        for p in Path(directory).iterdir()
        if p.is_file()
        and p.suffix.lower() in suffixes
        and not re.search(r"_PM_[a-f0-9]{12}$", p.stem, re.I)
    )
