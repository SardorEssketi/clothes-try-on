"""Face drift check (Milestone 3): did the generated image keep the visitor's face?

`FaceDriftChecker.check(person_photo, result_image)` returns a similarity in 0..1 and whether it
passes. If it fails, GenerationService regenerates ONCE and keeps the more similar result.

Face model (user decision 2026-12-04): OpenCV Zoo SFace + YuNet (see SFaceChecker and README).
What happens on drift depends on the generation profile (`face_drift` in each profile):
  measure     -> score computed and written to the CSV, never regenerates (test profile)
  regenerate  -> below `min_similarity`: one regeneration, the closer result kept (final profile)
NullChecker (checker: none) measures nothing and always passes.
Privacy: a checker works in memory only; it must not store or log images, faces or embeddings.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class DriftResult:
    ok: bool
    similarity: float | None    # 0..1, higher = same face; None when not measured
    detail: str = ""            # short reason, safe to log (no face data)


class FaceDriftChecker(ABC):
    name = "base"

    @abstractmethod
    def check(self, person_image: Path, result_image: bytes) -> DriftResult: ...


class NullChecker(FaceDriftChecker):
    """No face model configured: never blocks, never triggers a regeneration."""
    name = "none"

    def check(self, person_image: Path, result_image: bytes) -> DriftResult:
        return DriftResult(ok=True, similarity=None, detail="not measured (no face model configured)")


def get_checker(cfg: dict[str, Any] | None, root: Path | None = None) -> FaceDriftChecker:
    cfg = cfg or {}
    kind = cfg.get("checker", "none")
    if kind in (None, "none"):
        return NullChecker()
    if kind == "sface":
        base = root or Path(".")
        return SFaceChecker(base / cfg["detector_model"], base / cfg["recognizer_model"],
                            float(cfg["min_similarity"]))
    raise ValueError(f"Unknown face drift checker {kind!r}")


class SFaceChecker(FaceDriftChecker):
    """OpenCV Zoo: YuNet face detector (MIT) + SFace face recognizer (Apache-2.0).

    Detects the largest face in each image, aligns it, and compares the two embeddings with
    cosine similarity (OpenCV's own score, roughly -1..1; same person is usually well above 0.36).
    Embeddings exist only inside this call: nothing is stored, logged or returned except the score.
    """
    name = "sface"

    def __init__(self, detector_path: Path, recognizer_path: Path, min_similarity: float,
                 det_score: float = 0.6):
        import cv2  # local import: the kiosk runs without OpenCV when the check is off
        self.cv2 = cv2
        self.min_similarity = float(min_similarity)
        self.detector = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320), det_score, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

    def _decode(self, data: bytes):
        import numpy as np
        return self.cv2.imdecode(np.frombuffer(data, np.uint8), self.cv2.IMREAD_COLOR)

    def _feature(self, img):
        h, w = img.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(img)
        if faces is None or len(faces) == 0:
            return None
        face = max(faces, key=lambda f: f[2] * f[3])          # largest face
        return self.recognizer.feature(self.recognizer.alignCrop(img, face))

    def similarity(self, a: bytes, b: bytes) -> float | None:
        fa, fb = self._feature(self._decode(a)), self._feature(self._decode(b))
        if fa is None or fb is None:
            return None
        return float(self.recognizer.match(fa, fb, self.cv2.FaceRecognizerSF_FR_COSINE))

    def check(self, person_image: Path, result_image: bytes) -> DriftResult:
        sim = self.similarity(Path(person_image).read_bytes(), result_image)
        if sim is None:
            # No face found in one image: cannot judge; do not regenerate on a guess.
            return DriftResult(ok=True, similarity=None, detail="no face found")
        ok = sim >= self.min_similarity
        return DriftResult(ok=ok, similarity=round(sim, 4), detail="ok" if ok else "below threshold")
