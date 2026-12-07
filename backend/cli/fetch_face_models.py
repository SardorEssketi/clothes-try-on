"""Download the face models used by the face drift check (OpenCV Zoo) into models/face/.

    python -m cli.fetch_face_models

YuNet face detector: MIT. SFace face recognizer: Apache-2.0. See README, "To review before
commercial launch" (training data of these models is not stated by OpenCV Zoo).
"""
from __future__ import annotations

import httpx

from app.config import path

BASE = "https://github.com/opencv/opencv_zoo/raw/main/models/"
FILES = {
    "face_detection_yunet_2023mar.onnx": "face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx": "face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def main() -> None:
    out = path("models/face")
    out.mkdir(parents=True, exist_ok=True)
    for name, rel in FILES.items():
        dst = out / name
        if dst.exists() and dst.stat().st_size > 100_000:
            print(f"{name}: already there")
            continue
        r = httpx.get(BASE + rel, follow_redirects=True, timeout=300)
        r.raise_for_status()
        dst.write_bytes(r.content)
        print(f"{name}: {len(r.content):,} bytes")


if __name__ == "__main__":
    main()
