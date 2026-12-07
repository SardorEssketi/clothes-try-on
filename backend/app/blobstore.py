"""Vercel Blob (hosted mode): product photos and ad files.

One public store. Files are never overwritten (random suffix in every name), so a URL always means
the same bytes and can be cached for a month. Uploads from the admin's browser go straight to Blob
with a short-lived token from api/blob-upload.js (Node: the Python SDK cannot make client tokens);
this module uploads from scripts (cli.import_products) and deletes files when the owner deletes an
item. Credentials: BLOB_READ_WRITE_TOKEN (set when the store is connected to the project).

Only URLs of a Vercel Blob public store are accepted anywhere (`is_blob_url`): the backend downloads
product photos for the try-on call, and must never fetch an arbitrary address given to it.
"""
from __future__ import annotations

from urllib.parse import urlparse

BLOB_HOST_SUFFIX = ".public.blob.vercel-storage.com"


def is_blob_url(url: str | None) -> bool:
    if not url:
        return False
    u = urlparse(url)
    return u.scheme == "https" and bool(u.hostname) and u.hostname.endswith(BLOB_HOST_SUFFIX) and not u.username


def put(pathname: str, data: bytes, content_type: str) -> str:
    """Upload bytes as a public, immutable blob; returns its URL."""
    from vercel.blob import sync as blob
    r = blob.put_blob(pathname, data, access="public", content_type=content_type, content_length=len(data),
                      add_random_suffix=True)
    return r.url


def delete(urls: list[str | None]) -> int:
    """Delete these blobs (only real Blob URLs; others are ignored). Returns how many were sent."""
    urls = [u for u in urls if is_blob_url(u)]
    if not urls:
        return 0
    from vercel.blob import sync as blob
    blob.delete_blob(urls)
    return len(urls)
