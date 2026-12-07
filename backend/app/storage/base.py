"""StorageAdapter for result images. LAN mode now, cloud bucket later."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class StoredResult:
    token: str          # unguessable id used in the public link
    url: str            # link the QR code points to
    expires_at: datetime


class StorageAdapter(ABC):
    @abstractmethod
    def save(self, image: bytes, mime: str) -> StoredResult: ...

    @abstractmethod
    def load(self, token: str) -> tuple[bytes, str] | None:
        """Image bytes and mime, or None if unknown or expired."""

    @abstractmethod
    def info(self, token: str) -> StoredResult | None:
        """Link details without the image, or None if unknown or expired."""

    @abstractmethod
    def delete(self, token: str) -> bool:
        """Delete one result now (the visitor's "Delete now"). True if something was deleted."""

    @abstractmethod
    def purge_expired(self) -> int:
        """Delete expired results (and stray files no link points to); return how many were removed."""
