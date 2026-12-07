"""Budget guardrails for real (paid) generations.

- Hard caps: max real calls per run and per calendar day (local time), persisted in SQLite.
- Cache: results keyed by a hash of the input images + prompt + settings; a cache hit
  is free and does not count toward the caps.
- Estimate: cost of the planned calls, counting input images, shown before a real run.
- Usage CSV: one row per call with tokens and cost from the API response. No images,
  no prompts, no face data.
"""
from __future__ import annotations

import csv
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any

from app.db import BUDGET_LOCK, Database, as_bytes
from app.engines.base import GenerationResult, OutfitItem
from app.engines.prompt import build_prompt

CSV_FIELDS = [
    "timestamp", "label", "engine", "model", "quality", "size", "input_images", "cache_hit",
    "input_tokens", "input_image_tokens", "input_text_tokens", "output_tokens", "total_tokens",
    "cost_usd", "latency_s", "status", "face_similarity",
]


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Estimate:
    calls: int
    input_images: int
    per_call: list[float]

    @property
    def total(self) -> float:
        return sum(self.per_call)


class BudgetGuard:
    """`max_per_run` None = no per-run cap (hosted: there is no long-running process to count in).
    `tz` decides when a day starts (hosted servers run in UTC; None = this machine's local time)."""

    def __init__(self, db: Path | Database, max_per_run: int | None, max_per_day: int, tz: tzinfo | None = None):
        self.db = db if isinstance(db, Database) else Database(db)
        self.max_per_run = max_per_run
        self.max_per_day = max_per_day
        self.tz = tz
        self.run_count = 0
        with self.db.connect() as c:
            c.create_table("CREATE TABLE IF NOT EXISTS real_calls (ts TEXT NOT NULL, day TEXT NOT NULL)")

    def _now(self) -> datetime:
        return datetime.now(self.tz)

    def _count(self, c, day: str) -> int:
        row = c.execute("SELECT COUNT(*) AS n FROM real_calls WHERE day = ?", (day,)).fetchone()
        return int(row["n"])

    def today_count(self) -> int:
        with self.db.connect() as c:
            return self._count(c, self._now().date().isoformat())

    def remaining(self) -> int:
        left = self.max_per_day - self.today_count()
        if self.max_per_run is not None:
            left = min(left, self.max_per_run - self.run_count)
        return max(0, left)

    def check(self) -> None:
        if self.max_per_run is not None and self.run_count >= self.max_per_run:
            raise BudgetExceeded(f"per-run cap reached ({self.max_per_run} real generations)")
        if self.today_count() >= self.max_per_day:
            raise BudgetExceeded(f"daily cap reached ({self.max_per_day} real generations today)")

    def record(self) -> None:
        """Count one real call. Called before the request is sent, so a call that fails
        after reaching the API still counts (it may have been billed). The daily cap is checked
        again inside the same transaction, so parallel requests cannot go past it."""
        now = self._now()
        day = now.date().isoformat()
        with self.db.connect() as c:
            c.lock(BUDGET_LOCK)
            if self._count(c, day) >= self.max_per_day:
                raise BudgetExceeded(f"daily cap reached ({self.max_per_day} real generations today)")
            c.execute("INSERT INTO real_calls VALUES (?, ?)", (now.isoformat(), day))
        self.run_count += 1


def cache_key(person_image: Path, outfit: list[OutfitItem], settings: dict[str, Any]) -> str:
    h = hashlib.sha256()
    h.update(Path(person_image).read_bytes())
    for item in outfit:
        h.update(b"|item|" + item.product_id.encode())
        h.update(Path(item.image).read_bytes())
    h.update(build_prompt(outfit).encode())
    h.update(json.dumps(settings, sort_keys=True).encode())
    return h.hexdigest()


class ResultCache:
    def __init__(self, cache_dir: Path):
        self.dir = cache_dir
        self.dir.mkdir(parents=True, exist_ok=True)

    def get(self, key: str) -> GenerationResult | None:
        meta = self.dir / f"{key}.json"
        if not meta.exists():
            return None
        m = json.loads(meta.read_text())
        img = self.dir / m["file"]
        if not img.exists():
            return None
        return GenerationResult(image=img.read_bytes(), mime=m["mime"], latency_s=0.0,
                                tokens=m.get("tokens", {}), cost_usd=0.0,
                                engine=m["engine"], model=m["model"])

    def purge(self, max_age_s: float) -> int:
        """Delete cached results older than `max_age_s` (they are images of visitors too)."""
        cutoff = time.time() - max_age_s
        removed = 0
        for f in self.dir.iterdir():
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
                removed += 1
        return removed

    def put(self, key: str, res: GenerationResult) -> None:
        ext = {"image/png": ".png", "image/webp": ".webp"}.get(res.mime, ".jpg")
        (self.dir / f"{key}{ext}").write_bytes(res.image)
        (self.dir / f"{key}.json").write_text(json.dumps({
            "file": f"{key}{ext}", "mime": res.mime, "engine": res.engine, "model": res.model,
            "tokens": res.tokens, "original_cost_usd": res.cost_usd, "latency_s": res.latency_s,
        }))


class DbResultCache:
    """ResultCache in the database (hosted mode: no disk survives between requests)."""

    def __init__(self, db: Database):
        self.db = db
        with db.connect() as c:
            c.create_table(f"CREATE TABLE IF NOT EXISTS result_cache (key TEXT PRIMARY KEY, image {db.blob_type} NOT NULL,"
                      " meta TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL)")

    def get(self, key: str) -> GenerationResult | None:
        with self.db.connect() as c:
            row = c.execute("SELECT image, meta FROM result_cache WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        m = json.loads(row["meta"])
        return GenerationResult(image=as_bytes(row["image"]), mime=m["mime"], latency_s=0.0,
                                tokens=m.get("tokens", {}), cost_usd=0.0, engine=m["engine"], model=m["model"])

    def put(self, key: str, res: GenerationResult) -> None:
        meta = json.dumps({"mime": res.mime, "engine": res.engine, "model": res.model, "tokens": res.tokens,
                           "original_cost_usd": res.cost_usd, "latency_s": res.latency_s})
        with self.db.connect() as c:
            c.execute("INSERT INTO result_cache (key, image, meta, created_at) VALUES (?, ?, ?, ?)"
                      " ON CONFLICT (key) DO UPDATE SET image = excluded.image, meta = excluded.meta,"
                      " created_at = excluded.created_at", (key, res.image, meta, time.time()))

    def purge(self, max_age_s: float) -> int:
        with self.db.connect() as c:
            return c.execute("DELETE FROM result_cache WHERE created_at < ?", (time.time() - max_age_s,)).rowcount


def estimate(outfits: list[list[OutfitItem]], profile: dict[str, Any], pricing: dict[str, Any],
             est: dict[str, Any]) -> Estimate:
    """Estimated USD per call: documented per-image output price for the quality/size,
    plus input images and prompt text at the per-token input rates."""
    rates = pricing[profile["model"]]
    out_price = rates["output_per_image"][profile["quality"]][profile["size"]]
    per_call, images = [], 0
    for outfit in outfits:
        n_img = 1 + len(outfit)
        images += n_img
        in_img = n_img * est["input_image_tokens_per_image"] * rates["image_input_per_1m"] / 1_000_000
        in_txt = est["prompt_text_tokens"] * rates["text_input_per_1m"] / 1_000_000
        per_call.append(out_price + in_img + in_txt)
    return Estimate(calls=len(outfits), input_images=images, per_call=per_call)


def typical_latency(csv_path: Path, model: str, last: int = 20) -> float | None:
    """Median seconds of the last `last` real generations with this model (from the usage CSV),
    or None when there are none yet. Used for the estimated progress bar."""
    if not csv_path.exists():
        return None
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f)
                if r.get("engine") == "openai" and r.get("model") == model and r.get("status") in ("ok", "regen")
                and r.get("cache_hit") == "0" and r.get("latency_s")]
    return _median([float(r["latency_s"]) for r in rows[-last:]])


def _median(values: list[float]) -> float | None:
    vals = sorted(values)
    if not vals:
        return None
    n = len(vals)
    return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2


class UsageLog:
    def __init__(self, csv_path: Path):
        self.path = csv_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            with open(self.path, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, CSV_FIELDS).writeheader()
        else:
            self._upgrade_header()

    def _upgrade_header(self) -> None:
        """Older CSVs lack newer columns: rewrite once with the current header (old rows keep blanks)."""
        with open(self.path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
            header = rows and list(rows[0].keys())
        if header and header != CSV_FIELDS:
            with open(self.path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, CSV_FIELDS, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)

    def typical_latency(self, model: str) -> float | None:
        return typical_latency(self.path, model)

    def write(self, *, label: str, profile: dict[str, Any], input_images: int, cache_hit: bool,
              res: GenerationResult | None, status: str, face_similarity: float | None = None) -> None:
        row = usage_row(label=label, profile=profile, input_images=input_images, cache_hit=cache_hit,
                        res=res, status=status, face_similarity=face_similarity)
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, CSV_FIELDS).writerow(row)


def usage_row(*, label: str, profile: dict[str, Any], input_images: int, cache_hit: bool,
              res: GenerationResult | None, status: str, face_similarity: float | None = None) -> dict[str, Any]:
    """One usage record (CSV row / table row): tokens, cost, latency, face score. No images, no prompts."""
    t = res.tokens if res else {}
    row = {
        "timestamp": datetime.now().isoformat(timespec="seconds"), "label": label,
        "engine": res.engine if res else "", "model": profile["model"],
        "quality": profile["quality"], "size": profile["size"], "input_images": input_images,
        "cache_hit": int(cache_hit), "input_tokens": t.get("input_tokens", ""),
        "input_image_tokens": t.get("input_image_tokens", ""),
        "input_text_tokens": t.get("input_text_tokens", ""),
        "output_tokens": t.get("output_tokens", ""), "total_tokens": t.get("total_tokens", ""),
        "cost_usd": f"{res.cost_usd:.6f}" if res else "", "latency_s": f"{res.latency_s:.2f}" if res else "",
        "status": status,
        "face_similarity": "" if face_similarity is None else f"{face_similarity:.4f}",
    }
    return row


class DbUsageLog:
    """The usage CSV as a database table (hosted mode). Same columns, all text, as in the CSV."""

    def __init__(self, db: Database):
        self.db = db
        cols = ", ".join(f"{c} TEXT" for c in CSV_FIELDS)
        with db.connect() as c:
            c.create_table(f"CREATE TABLE IF NOT EXISTS usage_log ({cols})")

    def write(self, **kw: Any) -> None:
        row = usage_row(**kw)
        with self.db.connect() as c:
            c.execute(f"INSERT INTO usage_log ({', '.join(CSV_FIELDS)}) VALUES ({', '.join('?' * len(CSV_FIELDS))})",
                      [str(row[k]) for k in CSV_FIELDS])

    def typical_latency(self, model: str, last: int = 20) -> float | None:
        with self.db.connect() as c:
            rows = c.execute("SELECT latency_s FROM usage_log WHERE engine = 'openai' AND model = ?"
                             " AND status IN ('ok', 'regen') AND cache_hit = '0' AND latency_s <> ''"
                             " ORDER BY timestamp DESC LIMIT ?", (model, last)).fetchall()
        return _median([float(r["latency_s"]) for r in rows])
