"""Session-only cache. Publish an entry only after both PNGs are complete."""

import json
import shutil
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path

from PIL import Image
from photomaster.runtime import data_dir
from .image_normalizer import read_rgb
from .image_source import ImageSource, file_identity


class ImageCache:
    def __init__(self, limit=3):
        self.entries = OrderedDict()
        self.limit = limit
        self.lock = threading.RLock()

    def get(self, key):
        with self.lock:
            entry = self.entries.get(key)
            if entry and entry.path.is_file() and (entry.directory / "preview.png").is_file():
                self.entries.move_to_end(key)
                return entry

    def local(self, path):
        with self.lock:
            key = file_identity(path)
            hit = self.get(key)
            if hit:
                return hit
            image = read_rgb(path)
            if key != file_identity(path):
                raise ValueError("Tệp đã thay đổi trong lúc đọc. Hãy mở lại.")
            return self._publish(key, image)

    def photoshop(self, key, png):
        # Bridge already prepared a flattened RGB8 sRGB PNG at native resolution.
        with self.lock, Image.open(png) as image:
            if image.format != "PNG" or image.mode != "RGB":
                raise ValueError("Ảnh đệm Photoshop không phải PNG RGB.")
            return self._publish(key, image, png)

    def _publish(self, key, image, png=None):
        folder = Path(tempfile.mkdtemp(prefix="source-", dir=data_dir()))
        entry = ImageSource(key, folder)
        try:
            size = image.size
            if png is None:
                image.save(entry.path, compress_level=1)
            else:
                shutil.copyfile(png, entry.path)
            image.thumbnail((640, 640), Image.Resampling.LANCZOS)
            image.save(folder / "preview.png", compress_level=1)
            (folder / "session.json").write_text(
                json.dumps(
                    dict(
                        identity=key,
                        size=size,
                        preview=image.size,
                        color="sRGB",
                        bits=8,
                        origin="photoshop" if png else "file",
                    ),
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        old = self.entries.pop(key, None)
        self.entries[key] = entry
        if len(self.entries) > self.limit:
            _, old = self.entries.popitem(last=False)
        if old:
            shutil.rmtree(old.directory, ignore_errors=True)
        return entry

    def mask(self, key, image, edited=False):
        with self.lock:
            entry = self.get(key)
            if not entry:
                return
            dest = entry.directory / ("mask_edit.png" if edited else "mask.png")
            if image is None:
                dest.unlink(missing_ok=True)
                return
            tmp = dest.with_suffix(".part")
            try:
                image.convert("L").save(tmp, format="PNG", compress_level=1)
                tmp.replace(dest)
            finally:
                tmp.unlink(missing_ok=True)
