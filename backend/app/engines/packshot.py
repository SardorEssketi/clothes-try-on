"""Sample packshots: one product alone on a plain white background, generated from text.

POST /v1/images/generations (Create image reference on developers.openai.com, read 2026-12-04):
JSON body with model, prompt, size, quality, output_format, output_compression, n. GPT image
models always return base64 (data[0].b64_json) and token usage. `background` is left at its
default ("auto"); JPEG output has no transparency.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from app.engines.base import GenerationResult
from app.engines.openai_engine import GENERATIONS_URL, ImagesClient

SHOE_SLOTS = {"shoes"}


def packshot_prompt(look: str, category: str) -> str:
    view = (
        "a pair shown side by side, front three-quarter view"
        if category in SHOE_SLOTS
        else "front view, laid flat and neatly arranged"
    )
    return (
        f"E-commerce packshot photo of {look}. The item is shown alone, {view}, centred and filling "
        "about 80% of the frame, on a plain pure white background (#FFFFFF). Soft even studio light "
        "and a faint natural shadow. No person, no mannequin, no hanger, no props, no text, no logo, "
        "no label, no watermark. Photorealistic, sharp, true-to-life colour and fabric texture."
    )


def packshot_cache_key(prompt: str, profile: dict[str, Any]) -> str:
    h = hashlib.sha256(b"packshot|" + prompt.encode())
    h.update(json.dumps(profile, sort_keys=True).encode())
    return h.hexdigest()


def estimate_per_image(profile: dict[str, Any], pricing: dict[str, Any]) -> float:
    """Output cost (documented per-image price, else the assumed output tokens at the output
    token rate) + prompt text tokens. No input images."""
    rates = pricing[profile["model"]]
    per_image = (rates.get("output_per_image") or {}).get(profile["quality"], {}).get(profile["size"])
    if per_image is None:
        tokens = (rates.get("assumed_output_tokens_per_image") or {}).get(profile["quality"])
        if tokens is None:
            raise ValueError(f"no price or assumed output tokens for {profile['model']} at {profile['quality']}")
        per_image = tokens * rates["image_output_per_1m"] / 1_000_000
    return per_image + int(profile["prompt_text_tokens"]) * rates["text_input_per_1m"] / 1_000_000


class PackshotGenerator:
    name = "openai-packshot"

    def __init__(self, profile: dict[str, Any], client: ImagesClient):
        self.profile = profile
        self.client = client

    def build_request(self, prompt: str) -> dict[str, Any]:
        p = self.profile
        body: dict[str, Any] = {
            "model": p["model"], "prompt": prompt, "size": p["size"], "quality": p["quality"],
            "output_format": p["output_format"], "n": 1,
        }
        if p.get("output_compression") is not None and p["output_format"] in ("jpeg", "webp"):
            body["output_compression"] = int(p["output_compression"])
        return body

    def generate(self, prompt: str) -> GenerationResult:
        return self.client.call(GENERATIONS_URL, self.build_request(prompt), engine=self.name)
