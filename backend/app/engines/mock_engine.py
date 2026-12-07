"""MockEngine: instant placeholder image, zero cost. Used for all UI work and tests."""
from __future__ import annotations

import io
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from app.engines.base import GenerationResult, OutfitItem, TryOnEngine


class MockEngine(TryOnEngine):
    name = "mock"

    def __init__(self, size: tuple[int, int] = (1024, 1536), delay_s: float = 0.0):
        self.size = size
        self.delay_s = delay_s   # optional, to exercise the "generating" screen

    def generate(self, person_image: Path, outfit: list[OutfitItem]) -> GenerationResult:
        t0 = time.perf_counter()
        if self.delay_s:
            time.sleep(self.delay_s)

        try:
            with Image.open(person_image) as src:
                base = ImageOps.fit(ImageOps.exif_transpose(src).convert("RGB"), self.size)
        except (OSError, ValueError):
            base = Image.new("RGB", self.size, (60, 60, 70))

        img = ImageOps.grayscale(base).convert("RGB")
        draw = ImageDraw.Draw(img)
        w, h = self.size
        draw.rectangle([0, 0, w, 90], fill=(20, 20, 20))
        draw.text((24, 30), "MOCK RESULT - not a real try-on", fill=(255, 255, 255))

        # Item thumbnails down the right edge, in layering order.
        thumb, y = 180, 110
        for item in outfit:
            try:
                with Image.open(item.image) as it:
                    t = ImageOps.contain(it.convert("RGB"), (thumb, thumb))
            except (OSError, ValueError):
                t = Image.new("RGB", (thumb, thumb), (120, 120, 120))
            img.paste(t, (w - thumb - 20, y))
            draw.text((w - thumb - 20, y + thumb + 4), f"{item.slot}: {item.name}"[:30], fill=(255, 255, 0))
            y += thumb + 30

        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        return GenerationResult(
            image=buf.getvalue(), mime="image/jpeg",
            latency_s=time.perf_counter() - t0, tokens={}, cost_usd=0.0,
            engine=self.name, model="mock",
        )
