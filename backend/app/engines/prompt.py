"""Builds the try-on prompt from the selected items (already in layering order)."""
from __future__ import annotations

from app.engines.base import OutfitItem

FIXED_RULES = (
    "Rules:\n"
    "- Keep the person's face, identity, skin, hair, body shape, pose, framing and background exactly as in image 1.\n"
    "- Replace or add only the supplied items. Each item replaces whatever the person currently wears in that place.\n"
    "- Anything the visitor did not select stays exactly as in the original photo.\n"
    "- Add nothing else: no extra clothing, accessories, jewellery, text, logos or people.\n"
    "- From each product image take only the product itself; ignore any person, mannequin, hanger or background in it.\n"
    "- Reproduce each product's colour, pattern, material and details faithfully, with a realistic fit, "
    "natural folds and the same lighting as the original photo.\n"
    "- Output one photorealistic image of the same person, same camera angle and crop."
)


def build_prompt(outfit: list[OutfitItem]) -> str:
    lines = [
        "Virtual try-on. Image 1 is a photo of a person. "
        f"Images 2 to {len(outfit) + 1} are products to dress this person in:"
    ]
    for i, item in enumerate(outfit, start=2):
        what = f"{item.name} ({item.subtype})" if item.subtype and item.subtype != item.name else item.name
        lines.append(f"- Image {i}: {what}, worn {item.worn}.")
    return "\n".join(lines) + "\n\n" + FIXED_RULES
