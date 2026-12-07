# MediaPipe files served by the kiosk

- `pose_landmarker_lite.task`: MediaPipe Pose Landmarker (lite, float16), downloaded 2026-12-04 from
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task
  Licence: Apache License 2.0 (model card). Use: framing check only (is the whole body in the frame).
  The model card says identity recognition and surveillance are out of scope; this kiosk does neither.
- `wasm/`: MediaPipe Tasks Vision runtime from the npm package `@mediapipe/tasks-vision` (Apache-2.0),
  copied by `scripts/copy-mediapipe.mjs`.
- `magic_touch.tflite`: MediaPipe Interactive Segmenter "MagicTouch" (float32, v1, 6,227,884 bytes,
  sha256 e24338a7...4cd25), downloaded 2026-12-07 from
  https://storage.googleapis.com/mediapipe-models/interactive_segmenter/magic_touch/float32/1/magic_touch.tflite
  Licence: Apache License 2.0 (Google model card: "LICENSED UNDER Apache License, Version 2.0"); trained
  on Google's own data. Use: admin panel only, cutting a product out of its photo from a point the
  owner taps (default: the centre). Runs in the owner's browser; photos are not sent anywhere for it.
