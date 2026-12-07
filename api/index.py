"""Vercel entry point: the FastAPI backend (backend/app) serving /api/* and /r/<token>/image.

vercel.json rewrites those paths to this function and also passes the original path as
`?__path=...`. RestorePath puts it back before routing, so the FastAPI routes match whether or not
the platform already hands over the original path. Everything else (the kiosk page, the phone
download page, assets) is the static Vite build.
"""
import sys
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.main import app  # noqa: E402  (FastAPI instance; Vercel looks for `app`)


class RestorePath:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and b"__path=" in scope.get("query_string", b""):
            qs = parse_qsl(scope["query_string"].decode("latin-1"), keep_blank_values=True)
            original = next(v for k, v in qs if k == "__path")
            rest = urlencode([(k, v) for k, v in qs if k != "__path"])
            scope = dict(scope, path=original, raw_path=quote(original).encode(), query_string=rest.encode())
        await self.inner(scope, receive, send)


app.add_middleware(RestorePath)
