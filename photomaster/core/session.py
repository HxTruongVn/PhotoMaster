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
    analysis: Any = None
    automatic: Any = None
    layer_stack: Any = None
    layer_preview: Any = None
    region_masks: tuple = (None, None)
    local_identity: tuple | None = None
    mask_edit: tuple | None = None
    rotation_overridden: bool = False
    document_id: int = 0
    document_state: int | None = None
    proof_cache: tuple | None = None
    caf_patch: tuple | None = None
    history: list = field(default_factory=list)
    future: list = field(default_factory=list)

    def combined(self):
        from dataclasses import replace

        auto, manual = self.automatic, self.layer_stack
        if not auto:
            return manual
        if not manual:
            return auto
        if manual.identity != auto.identity or manual.size != auto.size:
            raise ValueError("Các lớp thuộc hai ảnh khác nhau.")
        return replace(auto, layers=auto.layers + manual.layers)

    def edited_mask(self, key):
        if self.mask_edit and self.mask_edit[0] == key:
            return self.mask_edit[1]
        return None
