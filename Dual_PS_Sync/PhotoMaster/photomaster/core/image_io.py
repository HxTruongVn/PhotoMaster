"""Image reading and atomic standalone JPEG output."""

import os
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .image_normalizer import read_rgb as read_rgb, SRGB


@contextmanager
def output_path(root, *, standalone, now=None):
    """Reserve an entire family of filenames until JPEG or PSD is committed."""
    t = now or datetime.now()
    folder = Path(root).resolve() / str(t.year) / f"thang {t.month:02}"
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{t.day:02}-{t.hour}h{t.minute}m{t.second}" + ("T" if standalone else "")
    n = 0
    while True:
        name = base if not n else f"{base}_{n}"
        n += 1
        dest = folder / (name + ".jpg")
        lock = dest.with_suffix(".pm-lock")
        try:
            lock.touch(exist_ok=False)
        except FileExistsError:
            continue
        try:
            if any(
                f.exists()
                for f in (
                    dest,
                    dest.with_suffix(".psd"),
                    dest.with_suffix(".png"),
                    folder / "Masks" / (name + ".png"),
                    folder / "Digital" / dest.name,
                )
            ):
                continue
            yield dest
            return
        finally:
            lock.unlink(missing_ok=True)


def publish(temp, dest):
    # Windows rename fails if the destination exists. POSIX rename would replace it.
    if os.name == "nt":
        os.rename(temp, dest)
    else:
        os.link(temp, dest)


def save_jpeg(image, folder, path, dpi, stopped):
    from tempfile import NamedTemporaryFile

    with output_path(folder, standalone=True) as dest:
        with NamedTemporaryFile(dir=dest.parent, suffix=".part", delete=False) as stream:
            temp = Path(stream.name)
        try:
            image.save(
                temp,
                format="JPEG",
                quality=98,
                subsampling=0,
                dpi=(dpi, dpi),
                icc_profile=SRGB.tobytes(),
            )
            if stopped():
                raise InterruptedError()
            publish(temp, dest)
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
