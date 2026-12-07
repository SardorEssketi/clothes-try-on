"""Product image prep: one consistent look for every catalog image.

Steps: EXIF orientation -> flatten transparency onto white -> trim the plain light border ->
centre on a white square with a margin -> resize -> JPEG. The original file is never changed.

`background_is_white` reports images whose corners are not white (photos on a coloured or busy
background, on a person or on a mannequin): those need background removal, which is a separate
step chosen in Milestone 3.
"""
from __future__ import annotations

from pathlib import Path

from typing import Protocol

from PIL import Image, ImageOps


def _load_rgb(src: Path) -> Image.Image:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            return bg
        return im.convert("RGB")


def background_is_white(im: Image.Image, white_threshold: int = 245, patch: int = 12) -> bool:
    """True when all four corner patches are (near) white."""
    w, h = im.size
    gray = im.convert("L")
    for box in ((0, 0), (w - patch, 0), (0, h - patch), (w - patch, h - patch)):
        region = gray.crop((box[0], box[1], box[0] + patch, box[1] + patch))
        if min(region.getdata()) < white_threshold - 15:
            return False
    return True


class BackgroundRemover(Protocol):
    """Hook for background removal (user decision 2026-12-04: skipped for now; no model chosen).

    An implementation returns the image with the background made pure white (RGB), or None when it
    cannot. Register it in `get_background_remover`; `product_prep.background_removal` selects it.
    Check the model weights' licence for commercial use before adding one (see README)."""
    name: str

    def __call__(self, im: Image.Image) -> Image.Image | None: ...


def get_background_remover(kind: str | None) -> BackgroundRemover | None:
    if kind in (None, "none"):
        return None
    raise ValueError(f"Unknown background remover {kind!r} (none implemented yet)")


def prep_product(src: Path, size: int = 1024, margin: float = 0.08, white_threshold: int = 245,
                 remover: BackgroundRemover | None = None) -> tuple[Image.Image, bool]:
    """Return (prepped square RGB image, whether the background is white after prep)."""
    im = _load_rgb(src)
    white = background_is_white(im, white_threshold)
    if not white and remover is not None:
        cleaned = remover(im)
        if cleaned is not None:
            im = cleaned.convert("RGB")
            white = background_is_white(im, white_threshold)
    if white:
        # Bounding box of everything darker than the background, then crop to it.
        mask = im.convert("L").point(lambda v: 255 if v < white_threshold else 0)
        bbox = mask.getbbox()
        if bbox:
            im = im.crop(bbox)
    w, h = im.size
    side = max(w, h)
    pad = round(side * margin / (1 - 2 * margin))
    canvas = Image.new("RGB", (side + 2 * pad, side + 2 * pad), (255, 255, 255))
    canvas.paste(im, ((canvas.width - w) // 2, (canvas.height - h) // 2))
    if canvas.width != size:
        canvas = canvas.resize((size, size), Image.Resampling.LANCZOS)
    return canvas, white
