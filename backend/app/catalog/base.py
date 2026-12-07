"""CatalogAdapter interface. The real store database will be another implementation."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

Section = Literal["men", "women", "unisex"]


@dataclass(frozen=True)
class Product:
    id: str
    name: dict[str, str]          # {"uz": ..., "ru": ..., "en": ...}
    category: str                 # slot id, see config/slots.yaml
    subtype: str                  # e.g. scarf, belt, watch, tshirt
    section: Section
    price: int | None             # in the catalog currency (UZS); None = not shown (hosted products have no price)
    sizes: list[str] = field(default_factory=list)
    image_path: str = ""          # project-relative path to the product image (original)
    is_sample: bool = False       # True for sample data; removed when the real store catalog is connected
    image_source: str = ""        # where the original image came from: commons | generated | provided | store
    colours: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class CatalogAdapter(ABC):
    @abstractmethod
    def list_products(self, section: Section | None = None, category: str | None = None) -> list[Product]:
        """Products for a section. 'men'/'women' also include 'unisex' items."""

    @abstractmethod
    def get_product(self, product_id: str) -> Product | None: ...

    @abstractmethod
    def image_file(self, product: Product) -> Path | None:
        """Absolute path to the product image to show and send to the engine (the prepped
        version when it exists, else the original), or None if missing."""

    def has_image(self, product: Product) -> bool:
        """Can this product be shown and tried on? (Products without an image are hidden.)"""
        return self.image_file(product) is not None

    def image_url(self, product: Product) -> str:
        """Where the kiosk loads the product image from."""
        return f"/api/products/{product.id}/image"
