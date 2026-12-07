"""Downscale images before upload (person ~1024 px, items ~768 px on the long side)."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps


def downscale_jpeg(src: Path | bytes, long_side: int, quality: int = 90) -> bytes:
    """Return JPEG bytes, EXIF-rotated, no larger than `long_side` on the long edge.

    Transparent images are flattened onto white (product cut-outs usually are).
    """
    with Image.open(io.BytesIO(src) if isinstance(src, bytes) else src) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        im.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        return buf.getvalue()
