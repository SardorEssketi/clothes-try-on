"""Outfit slot rules, driven entirely by config/slots.yaml.

Notices are returned as codes (not text) so the UI can show them in uz/ru/en.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.catalog.base import Product


@dataclass(frozen=True)
class Slot:
    id: str
    labels: dict[str, str]
    max_items: int
    layer: int
    worn: str
    conflicts: frozenset[str]


@dataclass
class Notice:
    code: str                     # replaced_conflict | replaced_same_slot | slot_full | outfit_full | unknown_slot
    slot: str
    removed: list[str] = field(default_factory=list)   # product ids removed

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "slot": self.slot, "removed": self.removed}


class SlotRules:
    def __init__(self, slots_cfg: dict[str, Any]):
        slots = [
            Slot(
                id=s["id"], labels=s["labels"], max_items=int(s["max_items"]),
                layer=int(s["layer"]), worn=s["worn"], conflicts=frozenset(s.get("conflicts") or []),
            )
            for s in slots_cfg["slots"]
        ]
        self.slots: dict[str, Slot] = {s.id: s for s in slots}
        self.subtype_worn: dict[str, str] = slots_cfg.get("subtype_worn") or {}
        # Conflicts are symmetric even if listed on one side only.
        self._conflicts: dict[str, set[str]] = {s.id: set(s.conflicts) for s in slots}
        for s in slots:
            for other in s.conflicts:
                if other not in self.slots:
                    raise ValueError(f"Slot {s.id!r} conflicts with unknown slot {other!r}")
                self._conflicts[other].add(s.id)

    def conflicts_of(self, slot_id: str) -> set[str]:
        return self._conflicts.get(slot_id, set())

    def worn(self, product: Product) -> str:
        return self.subtype_worn.get(product.subtype) or self.slots[product.category].worn

    def add(self, outfit: list[Product], product: Product, max_total: int) -> tuple[list[Product], list[Notice]]:
        """Return the new outfit after adding `product`, plus notices for the UI.

        - Conflicting slots are emptied (e.g. one_piece removes top and bottom).
        - A full single-item slot swaps the old item for the new one.
        - A full multi-item slot (e.g. accessories) refuses the new item.
        - The whole outfit is limited to `max_total` items.
        """
        slot = self.slots.get(product.category)
        if slot is None:
            return outfit, [Notice("unknown_slot", product.category)]
        if any(p.id == product.id for p in outfit):
            return outfit, []

        notices: list[Notice] = []
        result = list(outfit)

        conflicting = [p for p in result if p.category in self.conflicts_of(slot.id)]
        if conflicting:
            result = [p for p in result if p not in conflicting]
            notices.append(Notice("replaced_conflict", slot.id, [p.id for p in conflicting]))

        in_slot = [p for p in result if p.category == slot.id]
        if len(in_slot) >= slot.max_items:
            if slot.max_items == 1:
                result = [p for p in result if p.category != slot.id]
                notices.append(Notice("replaced_same_slot", slot.id, [p.id for p in in_slot]))
            else:
                return outfit, [Notice("slot_full", slot.id)]

        if len(result) >= max_total:
            return outfit, [Notice("outfit_full", slot.id)]

        result.append(product)
        return result, notices

    def remove(self, outfit: list[Product], product_id: str) -> list[Product]:
        return [p for p in outfit if p.id != product_id]

    def validate(self, outfit: list[Product], max_total: int) -> list[str]:
        """Errors for an outfit built elsewhere (e.g. the CLI). Empty list = valid."""
        errors: list[str] = []
        if not outfit:
            errors.append("outfit is empty")
        if len(outfit) > max_total:
            errors.append(f"{len(outfit)} items exceeds the limit of {max_total}")
        cats = [p.category for p in outfit]
        for c in set(cats):
            if c not in self.slots:
                errors.append(f"unknown slot {c!r}")
                continue
            if cats.count(c) > self.slots[c].max_items:
                errors.append(f"slot {c!r} holds {cats.count(c)} items, max {self.slots[c].max_items}")
            for other in self.conflicts_of(c):
                if other in cats:
                    errors.append(f"slot {c!r} cannot be combined with {other!r}")
        return sorted(set(errors))

    def layered(self, outfit: list[Product]) -> list[Product]:
        """Items in layering order (stable within a slot): the order sent to the engine."""
        return sorted(outfit, key=lambda p: self.slots[p.category].layer)
