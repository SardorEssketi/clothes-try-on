"""TryOnEngine interface. Add a provider by implementing `generate`."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class OutfitItem:
    product_id: str
    name: str            # English name, used in the prompt
    slot: str
    subtype: str
    worn: str            # where it is worn, from config/slots.yaml
    image: Path          # product image file


@dataclass
class GenerationResult:
    image: bytes                                   # encoded image (jpeg/png)
    mime: str
    latency_s: float
    tokens: dict[str, int] = field(default_factory=dict)  # input/output/total, as reported
    cost_usd: float = 0.0
    engine: str = ""
    model: str = ""


class TryOnEngine(ABC):
    name: str = "base"

    @abstractmethod
    def generate(self, person_image: Path, outfit: list[OutfitItem]) -> GenerationResult:
        """`outfit` is already in layering order. The person image is always sent first."""
