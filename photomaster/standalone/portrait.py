"""Pixel execution for standalone output and quick previews in either window."""

from PIL import ImageEnhance


def render_adjustment(image, box, operation):
    kind, amount = operation
    enhance = {"Độ sáng": ImageEnhance.Brightness, "Độ bão hòa": ImageEnhance.Color}[kind]
    return enhance(image.crop(box)).enhance(1 + amount / 100)
