"""Uploaded files on the PC: product photos and ad files in data/media/, served at /media/...

The PC's stand-in for Vercel Blob. Files are never overwritten (a random part in every name), so a
URL always means the same bytes and can be cached for good. Only these URLs are accepted for
products and ads (`is_media_url`), and only files inside data/media/ are ever read or deleted.

`is_file_url`, `file_path` and `delete` work in both places: hosted they mean Vercel Blob.
"""
from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import BinaryIO

from app.cloud import is_cloud

PREFIX = "/media/"
MEDIA_DIR = "data/media"
FOLDERS = ("products", "products/originals", "ads")
_NAME = re.compile(r"^(products|products/originals|ads)/[A-Za-z0-9][A-Za-z0-9._-]{0,150}$")
CHUNK = 1024 * 1024

# What may be uploaded where: content type -> (extension, magic-bytes check), and the size limit.
IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
VIDEO_TYPES = {"video/mp4": ".mp4"}
RULES = {
    "products": (IMAGE_TYPES, 15 * 1024 * 1024),
    "products/originals": (IMAGE_TYPES, 15 * 1024 * 1024),
    "ads": (IMAGE_TYPES | VIDEO_TYPES, 100 * 1024 * 1024),
}


def media_root() -> Path:
    from app.config import path
    return path(MEDIA_DIR)


def is_media_url(url: str | None) -> bool:
    if not url or not url.startswith(PREFIX):
        return False
    rel = url[len(PREFIX):]
    return bool(_NAME.match(rel)) and ".." not in rel


def local_path(url: str | None) -> Path | None:
    """The file behind a /media/ URL, if it is one and it exists."""
    if not is_media_url(url):
        return None
    root = media_root().resolve()
    f = (root / url[len(PREFIX):]).resolve()            # type: ignore[index]
    return f if f.is_relative_to(root) and f.is_file() else None


def looks_like(content_type: str, head: bytes) -> bool:
    """The first bytes match the declared type (a renamed file is refused)."""
    if content_type == "image/jpeg":
        return head[:3] == b"\xff\xd8\xff"
    if content_type == "image/png":
        return head[:8] == b"\x89PNG\r\n\x1a\n"
    if content_type == "image/webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if content_type == "video/mp4":
        return head[4:8] == b"ftyp"
    return False


class Refused(ValueError):
    pass


def save(folder: str, base_name: str, content_type: str, src: BinaryIO) -> str:
    """Copy an upload into data/media/<folder>/ under a new name; returns its /media/ URL."""
    if folder not in RULES:
        raise Refused("unknown folder")
    types, limit = RULES[folder]
    if content_type not in types:
        raise Refused(f"{content_type or 'this type'} is not allowed here")
    head = src.read(16)
    if not looks_like(content_type, head):
        raise Refused("the file is not what its type says")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", base_name).strip("-")[:60] or "file"
    rel = f"{folder}/{stem}-{secrets.token_hex(5)}{types[content_type]}"
    dest = media_root() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    size = len(head)
    try:
        with tmp.open("wb") as out:
            out.write(head)
            while chunk := src.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise Refused(f"larger than {limit // (1024 * 1024)} MB")
                out.write(chunk)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return PREFIX + rel


def put_bytes(folder: str, base_name: str, content_type: str, data: bytes) -> str:
    import io
    return save(folder, base_name, content_type, io.BytesIO(data))


# ---- both places ----

def is_file_url(url: str | None) -> bool:
    """A photo or ad address the app may store: Vercel Blob when hosted, /media/ on the PC."""
    if is_cloud():
        from app.blobstore import is_blob_url
        return is_blob_url(url)
    return is_media_url(url)


def delete(urls: list[str | None]) -> int:
    """Delete these stored files (anything else is ignored). Returns how many."""
    if is_cloud():
        from app import blobstore
        return blobstore.delete(urls)
    n = 0
    for u in urls:
        f = local_path(u)
        if f is not None:
            f.unlink(missing_ok=True)
            n += 1
    return n
