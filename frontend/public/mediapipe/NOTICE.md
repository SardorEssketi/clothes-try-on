# MediaPipe files served by the kiosk

- `pose_landmarker_lite.task`: MediaPipe Pose Landmarker (lite, float16), downloaded 2026-12-04 from
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task
  Licence: Apache License 2.0 (model card). Use: framing check only (is the whole body in the frame).
  The model card says identity recognition and surveillance are out of scope; this kiosk does neither.
- `wasm/`: MediaPipe Tasks Vision runtime from the npm package `@mediapipe/tasks-vision` (Apache-2.0),
  copied by `scripts/copy-mediapipe.mjs`.
