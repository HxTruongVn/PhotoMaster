"""Immutable identity and location of a completed snapshot."""

from dataclasses import dataclass
from pathlib import Path
from PIL import Image


def file_identity(path):
    path = Path(path).resolve()
    stat = path.stat()
    return str(path), stat.st_size, stat.st_mtime_ns


@dataclass(frozen=True)
class ImageSource:
    identity: tuple
    directory: Path

    @property
    def path(self):
        return self.directory / "source.png"

    def rgb(self, preview=False):
        with Image.open(self.directory / "preview.png" if preview else self.path) as im:
            return im.convert("RGB")
