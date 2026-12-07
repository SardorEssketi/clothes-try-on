/**
 * MediaPipe Pose Landmarker, loaded once from the kiosk's own server (public/mediapipe/):
 * no CDN, works offline. Used only for the framing check; landmarks never leave the browser.
 *
 * Warm-up: on the GPU the FIRST detection blocks the page for 5-9 s (shaders compile; measured on
 * an RTX 4050), later ones take ~10-25 ms. `warmUpPose` does that first detection once, when the
 * kiosk starts, so a visitor never sees the camera screen freeze.
 */
import { FilesetResolver, PoseLandmarker } from '@mediapipe/tasks-vision'

let loading: Promise<PoseLandmarker> | null = null

export function getPoseLandmarker(): Promise<PoseLandmarker> {
  if (!loading) {
    loading = (async () => {
      const vision = await FilesetResolver.forVisionTasks('/mediapipe/wasm')
      const options = (delegate: 'GPU' | 'CPU') => ({
        baseOptions: { modelAssetPath: '/mediapipe/pose_landmarker_lite.task', delegate },
        runningMode: 'VIDEO' as const,
        numPoses: 2, // to notice a second person in the frame
        minPoseDetectionConfidence: 0.5,
        minPosePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      })
      try {
        return await PoseLandmarker.createFromOptions(vision, options('GPU'))
      } catch {
        return await PoseLandmarker.createFromOptions(vision, options('CPU'))
      }
    })()
    loading.catch(() => {
      loading = null // allow a later retry
    })
  }
  return loading
}

/** One clock for every detectForVideo call: the landmarker refuses a timestamp that is not later
 *  than the last one, and the camera screen and the presence check share one landmarker. */
let lastTs = 0
export function poseTimestamp(): number {
  lastTs = Math.max(performance.now(), lastTs + 1)
  return lastTs
}

let warming: Promise<void> | null = null

/** Load the model and run one detection on a blank frame. Safe to call many times; failures are ignored
 *  (the camera screen then loads the model itself, or works without the check). */
export function warmUpPose(): Promise<void> {
  warming ??= (async () => {
    try {
      const pl = await getPoseLandmarker()
      // Let the "getting ready" screen paint before the page blocks.
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 50)))
      const c = document.createElement('canvas')
      c.width = 256
      c.height = 256
      c.getContext('2d')!.fillRect(0, 0, 256, 256)
      pl.detectForVideo(c, poseTimestamp())
    } catch {
      warming = null
    }
  })()
  return warming
}
