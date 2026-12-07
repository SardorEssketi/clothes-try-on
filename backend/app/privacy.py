"""Privacy (Milestone 4): delete what we must not keep, and keep result links out of logs.

What holds an image of a visitor, and how long it lives:
  data/captures/  the camera photo     deleted right after the generation call (finally block);
                                       anything left by a crash is removed here after a few minutes
  data/results/   the result image     deleted when its link expires (storage.link_ttl_hours, 24 h)
  data/cache/     cached results       same 24 h limit
`purge_all` runs at startup (crash recovery) and then every `privacy.purge_every_min` minutes.

Logs: no image, face or landmark data is ever logged. The usage CSV holds tokens, cost and a face
similarity number only. The access log would show result links (/r/<token>), and a link opens the
visitor's image, so tokens are replaced with "<token>" before a line is written.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any, Callable

from app.cloud import captures_dir
from app.config import settings

log = logging.getLogger("kiosk.privacy")


def _retention() -> dict[str, float]:
    s = settings()
    p = s.get("privacy", {})
    return {
        "result_s": float(s["storage"]["link_ttl_hours"]) * 3600,
        "capture_s": float(p.get("capture_max_age_min", 5)) * 60,
        "every_s": float(p.get("purge_every_min", 10)) * 60,
    }


def purge_captures(max_age_s: float) -> int:
    d = captures_dir()
    if not d.exists():
        return 0
    cutoff = time.time() - max_age_s
    removed = 0
    for f in d.iterdir():
        if f.is_file() and f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)
            removed += 1
    return removed


def purge_all(storage: Any, cache: Any) -> dict[str, int]:
    """Delete expired results, old cache entries and leftover captures. Returns counts only."""
    r = _retention()
    counts = {
        "results": storage.purge_expired(),
        "cache": cache.purge(r["result_s"]),
        "captures": purge_captures(r["capture_s"]),
    }
    if any(counts.values()):
        log.info("privacy purge: %s", counts)      # counts only, never file names or tokens
    return counts


def start_purger(run: Callable[[], Any]) -> threading.Event:
    """Run `run` now and then every `privacy.purge_every_min` minutes in a daemon thread."""
    stop = threading.Event()
    every = _retention()["every_s"]

    def loop() -> None:
        while True:
            try:
                run()
            except Exception as e:  # keep the kiosk running; say what failed, nothing more
                log.warning("privacy purge failed: %s", type(e).__name__)
            if stop.wait(every):
                return

    threading.Thread(target=loop, name="privacy-purge", daemon=True).start()
    return stop


# ---- result links out of logs ----

_TOKEN_IN_PATH = re.compile(r"(/(?:r|api/results)/)[A-Za-z0-9_\-]{8,}")


def redact(text: str) -> str:
    return _TOKEN_IN_PATH.sub(r"\1<token>", text)


class RedactTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        return True


def install_log_redaction() -> None:
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn", "fastapi"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, RedactTokens) for f in lg.filters):
            lg.addFilter(RedactTokens())
