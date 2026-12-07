"""OpenAIEngine: one POST /v1/images/edits call per outfit.

Request shape follows the edit endpoint reference on developers.openai.com
(read 2026-12-04): JSON body, `images` = array of {image_url: <data URL>}, up to 16
for GPT image models. The person photo is always first, then the items in layering
order. `input_fidelity` is sent only when the profile sets it ("For gpt-image-2,
omit this parameter"). The image comes back in data[0].b64_json and token usage in
`usage` (input_tokens, input_tokens_details{image_tokens,text_tokens}, output_tokens,
total_tokens).

The API key is read from the environment and never logged or put in error messages.
"""
from __future__ import annotations

import base64
import os
import time
from pathlib import Path
from typing import Any

import httpx

from app.engines.base import GenerationResult, OutfitItem, TryOnEngine
from app.engines.prompt import build_prompt
from app.imaging.resize import downscale_jpeg

EDITS_URL = "https://api.openai.com/v1/images/edits"
GENERATIONS_URL = "https://api.openai.com/v1/images/generations"
MIME = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


class EngineError(RuntimeError):
    """A failed generation. The message is safe to show and log (no key, no images)."""


class RateLimitStop(EngineError):
    """Rate limited twice in a row: stop the run and report."""


def _data_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def cost_from_usage(usage: dict[str, Any], rates: dict[str, float]) -> float:
    """USD cost from the response's token usage and the per-1M token rates in config."""
    details = usage.get("input_tokens_details") or {}
    image_in = int(details.get("image_tokens", 0))
    text_in = int(details.get("text_tokens", 0))
    if not details:  # no breakdown: treat all input as image input (the dearer rate)
        image_in = int(usage.get("input_tokens", 0))
    out = int(usage.get("output_tokens", 0))
    return (
        text_in * rates["text_input_per_1m"]
        + image_in * rates["image_input_per_1m"]
        + out * rates["image_output_per_1m"]
    ) / 1_000_000


class ImagesClient:
    """POST to an OpenAI Images endpoint: wait and retry once on 429, then stop; parse the
    base64 image and token usage. Shared by the try-on engine (edits) and packshots (generations)."""

    def __init__(self, rates: dict[str, float], http_timeout_s: float = 180.0, rate_limit_wait_s: float = 20.0,
                 api_key: str | None = None, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        self.rates = rates
        self.http_timeout_s = http_timeout_s
        self.rate_limit_wait_s = rate_limit_wait_s
        self._key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        self._transport = transport
        self._sleep = sleep
        if not self._key:
            raise EngineError("OPENAI_API_KEY is not set (expected in .env)")

    def _post(self, url: str, body: dict[str, Any]) -> httpx.Response:
        with httpx.Client(transport=self._transport, timeout=self.http_timeout_s) as c:
            return c.post(url, json=body, headers={"Authorization": f"Bearer {self._key}"})

    @staticmethod
    def _error_text(r: httpx.Response) -> str:
        try:
            err = r.json().get("error") or {}
            msg = str(err.get("message") or "")[:300]
            code = err.get("code") or err.get("type") or ""
        except ValueError:
            msg, code = r.text[:200], ""
        return f"HTTP {r.status_code} {code}: {msg}".strip()

    def call(self, url: str, body: dict[str, Any], engine: str) -> GenerationResult:
        t0 = time.perf_counter()
        for attempt in (1, 2):
            try:
                r = self._post(url, body)
            except httpx.TimeoutException:
                raise EngineError(f"no response within {self.http_timeout_s:.0f} s") from None
            except httpx.HTTPError as e:
                raise EngineError(f"network error: {type(e).__name__}") from None
            if r.status_code == 429:
                if attempt == 1:
                    wait = self.rate_limit_wait_s
                    try:
                        wait = max(wait, float(r.headers.get("retry-after", 0)))
                    except ValueError:
                        pass
                    self._sleep(wait)
                    continue
                raise RateLimitStop("rate limited twice: " + self._error_text(r))
            break
        latency = time.perf_counter() - t0

        if r.status_code != 200:
            raise EngineError(self._error_text(r))
        data = r.json()
        try:
            image = base64.b64decode(data["data"][0]["b64_json"])
        except (KeyError, IndexError, TypeError, ValueError):
            raise EngineError("response has no image (data[0].b64_json missing)") from None

        usage = data.get("usage") or {}
        details = usage.get("input_tokens_details") or {}
        tokens = {
            "input_tokens": int(usage.get("input_tokens", 0)),
            "input_image_tokens": int(details.get("image_tokens", 0)),
            "input_text_tokens": int(details.get("text_tokens", 0)),
            "output_tokens": int(usage.get("output_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }
        fmt = data.get("output_format") or body.get("output_format", "jpeg")
        return GenerationResult(
            image=image, mime=MIME.get(fmt, "image/jpeg"), latency_s=latency, tokens=tokens,
            cost_usd=cost_from_usage(usage, self.rates), engine=engine, model=body["model"],
        )


class OpenAIEngine(TryOnEngine):
    name = "openai"

    def __init__(
        self,
        profile: dict[str, Any],
        rates: dict[str, float],
        person_long_side: int = 1024,
        item_long_side: int = 768,
        http_timeout_s: float = 180.0,
        rate_limit_wait_s: float = 20.0,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,   # tests inject a mock transport
        sleep=time.sleep,
    ):
        self.profile = profile
        self.person_long_side = person_long_side
        self.item_long_side = item_long_side
        self.client = ImagesClient(rates, http_timeout_s, rate_limit_wait_s, api_key, transport, sleep)

    def build_request(self, person_image: Path, outfit: list[OutfitItem]) -> dict[str, Any]:
        p = self.profile
        images = [{"image_url": _data_url(downscale_jpeg(person_image, self.person_long_side))}]
        images += [{"image_url": _data_url(downscale_jpeg(i.image, self.item_long_side))} for i in outfit]
        body: dict[str, Any] = {
            "model": p["model"],
            "images": images,
            "prompt": build_prompt(outfit),
            "size": p["size"],
            "quality": p["quality"],
            "output_format": p["output_format"],
            "n": 1,
        }
        if p.get("output_compression") is not None and p["output_format"] in ("jpeg", "webp"):
            body["output_compression"] = int(p["output_compression"])
        if p.get("input_fidelity"):
            body["input_fidelity"] = p["input_fidelity"]
        return body

    def generate(self, person_image: Path, outfit: list[OutfitItem]) -> GenerationResult:
        if len(outfit) > int(self.profile["max_items"]):
            raise EngineError(f"{len(outfit)} items exceeds the profile limit of {self.profile['max_items']}")
        return self.client.call(EDITS_URL, self.build_request(person_image, outfit), engine=self.name)
