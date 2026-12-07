"""GenerationService: the only path to a generation. Cache -> caps -> engine -> log."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.budget.guard import (BudgetExceeded, BudgetGuard, DbResultCache, DbUsageLog, ResultCache, UsageLog,
                              cache_key)
from app.cloud import is_cloud
from app.config import path, profile as get_profile, settings
from app.db import get_db
from app.engines.base import GenerationResult, OutfitItem, TryOnEngine
from app.engines.mock_engine import MockEngine
from app.engines.openai_engine import EngineError
from app.quality.face_drift import DriftResult, FaceDriftChecker, NullChecker, get_checker


@dataclass
class Outcome:
    result: GenerationResult
    cache_hit: bool
    attempts: int = 1                     # 2 when the face drift check triggered one regeneration
    drift: DriftResult | None = None


class GenerationService:
    def __init__(self, engine: TryOnEngine, profile: dict[str, Any], guard: BudgetGuard,
                 cache: ResultCache | DbResultCache, log: UsageLog | DbUsageLog,
                 drift: FaceDriftChecker | None = None):
        self.engine = engine
        self.profile = profile
        self.guard = guard
        self.cache = cache
        self.log = log
        self.drift = drift or NullChecker()
        # Per profile (user decision): "measure" = score only, never regenerate (test);
        # "regenerate" = one regeneration when below the threshold (final).
        self.drift_mode = profile.get("face_drift", "measure")

    @property
    def is_real(self) -> bool:
        return not isinstance(self.engine, MockEngine)

    def _settings_key(self) -> dict[str, Any]:
        p = self.profile
        return {"engine": self.engine.name, "model": p["model"], "quality": p["quality"], "size": p["size"],
                "input_fidelity": p.get("input_fidelity"), "output_format": p["output_format"],
                "output_compression": p.get("output_compression")}

    def _call(self, person_image: Path, outfit: list[OutfitItem], label: str,
              status: str) -> tuple[GenerationResult, DriftResult]:
        """One engine call + face check. Real calls: caps checked and counted first, then logged
        with their cost and face similarity score (a number only; no face data)."""
        n_images = 1 + len(outfit)
        if self.is_real:
            self.guard.check()            # raises BudgetExceeded
            self.guard.record()
        try:
            res = self.engine.generate(person_image, outfit)
        except Exception as e:
            self.log.write(label=label, profile=self.profile, input_images=n_images,
                           cache_hit=False, res=None, status=f"error: {type(e).__name__}")
            raise
        drift = self.drift.check(person_image, res.image)
        if self.is_real:
            self.log.write(label=label, profile=self.profile, input_images=n_images, cache_hit=False,
                           res=res, status=status, face_similarity=drift.similarity)
        return res, drift

    def generate(self, person_image: Path, outfit: list[OutfitItem], label: str = "") -> Outcome:
        """Cache -> caps -> engine -> face drift check -> at most one regeneration -> cache + log."""
        key = cache_key(person_image, outfit, self._settings_key())
        if self.is_real:
            hit = self.cache.get(key)
            if hit is not None:
                self.log.write(label=label, profile=self.profile, input_images=1 + len(outfit),
                               cache_hit=True, res=hit, status="cache")
                return Outcome(hit, True)

        res, drift = self._call(person_image, outfit, label, "ok")
        attempts = 1
        can_retry = not self.is_real or self.guard.remaining() > 0
        if not drift.ok and self.drift_mode == "regenerate" and can_retry:
            attempts = 2
            try:
                res2, drift2 = self._call(person_image, outfit, f"{label}/regen", "regen")
            except (EngineError, BudgetExceeded):
                res2 = None                # keep the first result
            if res2 is not None and (drift2.ok or (drift2.similarity or 0) > (drift.similarity or 0)):
                res, drift = res2, drift2
        if self.is_real:
            self.cache.put(key, res)
        return Outcome(res, False, attempts, drift)


def build_service(real: bool, profile_name: str | None = None) -> GenerationService:
    """MockEngine unless `real` is True (the explicit --real flag)."""
    s = settings()
    prof = get_profile(profile_name)
    if real:
        from app.engines.openai_engine import OpenAIEngine
        engine: TryOnEngine = OpenAIEngine(
            profile=prof, rates=s["pricing"][prof["model"]],
            person_long_side=s["images"]["person_long_side"], item_long_side=s["images"]["item_long_side"],
            http_timeout_s=float(s["openai"]["http_timeout_s"]),
            rate_limit_wait_s=float(s["budget"]["rate_limit_retry_wait_s"]),
        )
    else:
        engine = MockEngine()
    b = s["budget"]
    drift_cfg = s.get("quality", {}).get("face_drift")
    if is_cloud():
        # Hosted: everything in the database; no per-run cap (no long-running process); the day
        # starts in the store's time zone. The face models are not in the repository (fetched
        # locally by cli.fetch_face_models) and OpenCV is not in the Vercel requirements, so
        # without either the check is off instead of failing.
        from importlib.util import find_spec
        from zoneinfo import ZoneInfo
        db = get_db()
        guard = BudgetGuard(db, None, int(b["max_real_per_day"]), ZoneInfo(b.get("timezone", "Asia/Tashkent")))
        cache: ResultCache | DbResultCache = DbResultCache(db)
        log: UsageLog | DbUsageLog = DbUsageLog(db)
        if drift_cfg and drift_cfg.get("checker") == "sface" and not (
                find_spec("cv2") is not None
                and path(drift_cfg["detector_model"]).exists() and path(drift_cfg["recognizer_model"]).exists()):
            drift_cfg = None
    else:
        guard = BudgetGuard(path(s["catalog"]["db_path"]), int(b["max_real_per_run"]), int(b["max_real_per_day"]))
        cache = ResultCache(path(b["cache_dir"]))
        log = UsageLog(path(b["usage_csv"]))
    return GenerationService(engine=engine, profile=prof, guard=guard, cache=cache, log=log,
                             drift=get_checker(drift_cfg, root=path(".")))
