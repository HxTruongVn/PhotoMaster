"""Mutable per-window state. Never share selections between source identities."""

from dataclasses import dataclass, field
from typing import Any
from .image_cache import ImageCache


@dataclass
class EditSession:
    sources: ImageCache = field(default_factory=ImageCache)
    paths: list[str] = field(default_factory=list)
    preview: Any = None
    landmarks: dict | None = None
    mask_edit: tuple | None = None
    rotation_overridden: bool = False
    document_id: int = 0
    document_state: int | None = None
    proof_cache: tuple | None = None
    history: list = field(default_factory=list)
    future: list = field(default_factory=list)

    def edited_mask(self, key):
        if self.mask_edit and self.mask_edit[0] == key:
            return self.mask_edit[1]
        return None
