/**
 * Live camera with the framing check. Used by the camera screen and the hidden settings screen.
 *
 * - opens the configured camera at its highest resolution, applies rotation (sideways webcams)
 * - the preview shows exactly the photo area: a 2:3 crop that follows the person (autoCrop)
 * - pose detection every 100 ms on a small copy; nothing leaves the browser
 * - optional debug overlay: landmarks (green = needed and OK, red = needed and failing) + the rule
 * - `grab()` returns the current photo area at full resolution (never mirrored) with its framing
 */
import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type ReactNode } from 'react'

import { drawRotated, openCamera, rotatedSize, type CameraSettings, type OpenCamera } from '@/lib/camera'
import { assessFraming, autoCrop, type Framing, type FramingLimits, type Need, type Point, type Rect } from '@/lib/framing'
import { getPoseLandmarker } from '@/lib/pose'
import type { PoseLandmarker } from '@mediapipe/tasks-vision'

export const OUT_W = 1024
export const OUT_H = 1536
const CHECK_EVERY_MS = 100
const DETECT_SIDE = 640
/** The framing state changes only after this many checks in a row agree (no flicker). */
const STABLE_CHECKS = 2

export type CameraStatus = 'loading' | 'ready' | 'failed'
export type PoseState = 'loading' | 'ready' | 'unavailable'

export interface CameraViewHandle {
  /** Current photo area at OUT_W x OUT_H, plus a fresh framing check of that same moment. */
  grab(): { canvas: HTMLCanvasElement; framing: Framing | null } | null
  /** Last detected poses in rotated-frame coordinates (for the field-of-view tool). */
  poses(): Point[][]
}

export interface CameraViewProps {
  camera: CameraSettings
  limits: FramingLimits
  need: Need
  debug: boolean
  className?: string
  children?: ReactNode
  onStatus?: (s: CameraStatus) => void
  onPoseState?: (s: PoseState) => void
  onFraming?: (f: Framing) => void
  onOpened?: (info: Omit<OpenCamera, 'stream'>) => void
}

export const CameraView = forwardRef<CameraViewHandle, CameraViewProps>(function CameraView(
  { camera, limits, need, debug, className, children, onStatus, onPoseState, onFraming, onOpened },
  ref,
) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const poseRef = useRef<PoseLandmarker | null>(null)
  const [ready, setReady] = useState(false)
  const [poseState, setPoseState] = useState<PoseState>('loading')

  // Everything the animation/detection loops read, kept in refs (no re-render per frame).
  const live = useRef({
    poses: [] as Point[][],
    target: { x: 0, y: 0, w: 1, h: 1 } as Rect,
    shown: null as Rect | null,
    framing: null as Framing | null,
    lastTs: 0,
    streak: { ok: false, n: 0 },
  })
  const props = useRef({ camera, limits, need, debug, onFraming })
  props.current = { camera, limits, need, debug, onFraming }

  // Camera stream (reopened when the device changes).
  useEffect(() => {
    let stream: MediaStream | null = null
    let cancelled = false
    setReady(false)
    onStatus?.('loading')
    if (!navigator.mediaDevices) {
      onStatus?.('failed')
      return
    }
    openCamera(camera)
      .then((cam) => {
        if (cancelled) return cam.stream.getTracks().forEach((tr) => tr.stop())
        stream = cam.stream
        const v = videoRef.current!
        v.srcObject = cam.stream
        v.onloadedmetadata = () => {
          void v.play().catch(() => undefined)
          setReady(true)
          onStatus?.('ready')
          onOpened?.({ label: cam.label, deviceId: cam.deviceId, width: v.videoWidth, height: v.videoHeight })
        }
      })
      .catch(() => !cancelled && onStatus?.('failed'))
    return () => {
      cancelled = true
      stream?.getTracks().forEach((tr) => tr.stop())
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera.device_id, camera.device_label])

  // Pose model (local files). Without it the kiosk still works, without the check.
  useEffect(() => {
    let alive = true
    getPoseLandmarker()
      .then((pl) => {
        if (!alive) return
        poseRef.current = pl
        setPoseState('ready')
        onPoseState?.('ready')
      })
      .catch(() => {
        if (!alive) return
        setPoseState('unavailable')
        onPoseState?.('unavailable')
      })
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  /** Detect on the current frame; updates the crop target and returns the framing for it. */
  function detect(): Framing | null {
    const v = videoRef.current
    const pl = poseRef.current
    if (!v || !pl || !v.videoWidth || v.readyState < 2) return null
    const { camera: cam, limits: lim, need: nd } = props.current
    const { w: fw, h: fh } = rotatedSize(v.videoWidth, v.videoHeight, cam.rotation)
    const scale = DETECT_SIDE / Math.max(fw, fh)
    const small = detectCanvas(Math.round(fw * scale), Math.round(fh * scale))
    drawRotated(small.getContext('2d')!, v, cam.rotation)
    const L = live.current
    const ts = Math.max(performance.now(), L.lastTs + 1)
    L.lastTs = ts
    const poses = pl.detectForVideo(small, ts).landmarks as Point[][]
    L.poses = poses
    L.target = autoCrop(fw, fh, poses.length === 1 ? poses[0] : null, nd, lim.min_visibility)
    return assessFraming(poses, L.target, nd, lim)
  }

  // Live framing check.
  useEffect(() => {
    if (!ready || poseState !== 'ready') return
    const id = setInterval(() => {
      const f = detect()
      if (!f) return
      const L = live.current
      L.streak.n = L.streak.ok === f.ok ? L.streak.n + 1 : 1
      L.streak.ok = f.ok
      // Change ok/not-ok only when stable; while not ok, keep the hint current.
      const prev = L.framing
      if (!prev || L.streak.n >= STABLE_CHECKS || (!prev.ok && !f.ok)) {
        L.framing = f
        props.current.onFraming?.(f)
      }
    }, CHECK_EVERY_MS)
    return () => clearInterval(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, poseState])

  // Preview: draw the (smoothed) photo area every animation frame, plus the debug overlay.
  useEffect(() => {
    if (!ready) return
    let raf = 0
    const draw = () => {
      raf = requestAnimationFrame(draw)
      const v = videoRef.current
      const c = canvasRef.current
      if (!v || !c || !v.videoWidth) return
      const w = Math.round(c.clientWidth * devicePixelRatio)
      const h = Math.round(c.clientHeight * devicePixelRatio)
      if (c.width !== w || c.height !== h) Object.assign(c, { width: w, height: h })
      const { camera: cam, need: nd, limits: lim } = props.current
      const L = live.current
      if (poseRef.current === null) {
        const { w: fw, h: fh } = rotatedSize(v.videoWidth, v.videoHeight, cam.rotation)
        L.target = autoCrop(fw, fh, null, nd, lim.min_visibility)
      }
      const t = L.target
      const s = L.shown ?? t
      const k = 0.18 // glide toward the person, no jumps
      L.shown = { x: s.x + (t.x - s.x) * k, y: s.y + (t.y - s.y) * k, w: t.w, h: t.h }
      const ctx = c.getContext('2d')!
      drawRotated(ctx, v, cam.rotation, L.shown, cam.mirror)
      if (props.current.debug) drawDebug(ctx, L.poses, L.shown, L.framing, cam.mirror, v, cam.rotation, lim)
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [ready])

  useImperativeHandle(ref, () => ({
    grab() {
      const v = videoRef.current
      if (!v || !v.videoWidth) return null
      const framing = detect()
      const { camera: cam, need: nd, limits: lim } = props.current
      const { w: fw, h: fh } = rotatedSize(v.videoWidth, v.videoHeight, cam.rotation)
      const crop = framing ? live.current.target : autoCrop(fw, fh, null, nd, lim.min_visibility)
      const canvas = document.createElement('canvas')
      canvas.width = OUT_W
      canvas.height = OUT_H
      drawRotated(canvas.getContext('2d')!, v, cam.rotation, crop, false)
      return { canvas, framing }
    },
    poses: () => live.current.poses,
  }))

  return (
    <div className={`relative overflow-hidden bg-foreground ${className ?? ''}`}>
      <video ref={videoRef} autoPlay playsInline muted className="pointer-events-none absolute size-px opacity-0" />
      <canvas ref={canvasRef} className="absolute inset-0 size-full" />
      {children}
    </div>
  )
})

let _detect: HTMLCanvasElement | null = null
function detectCanvas(w: number, h: number): HTMLCanvasElement {
  _detect ??= document.createElement('canvas')
  if (_detect.width !== w || _detect.height !== h) Object.assign(_detect, { width: w, height: h })
  return _detect
}

const BONES: [number, number][] = [
  [11, 12], [11, 23], [12, 24], [23, 24], [11, 13], [13, 15], [12, 14], [14, 16],
  [23, 25], [25, 27], [27, 29], [29, 31], [27, 31], [24, 26], [26, 28], [28, 30], [30, 32], [28, 32],
]

function drawDebug(
  ctx: CanvasRenderingContext2D,
  poses: Point[][],
  crop: Rect,
  framing: Framing | null,
  mirror: boolean,
  v: HTMLVideoElement,
  rotation: CameraSettings['rotation'],
  lim: FramingLimits,
) {
  const { width: W, height: H } = ctx.canvas
  const px = (p: Point) => {
    const x = (p.x - crop.x) / crop.w
    return { x: (mirror ? 1 - x : x) * W, y: ((p.y - crop.y) / crop.h) * H }
  }
  const checked = new Set(framing?.checked ?? [])
  const failed = new Set(framing?.failed ?? [])
  const u = W / 400
  ctx.save()
  // margin box
  ctx.strokeStyle = 'rgba(255,255,255,0.6)'
  ctx.setLineDash([6 * u, 6 * u])
  ctx.lineWidth = 1.5 * u
  ctx.strokeRect(lim.margin * W, lim.margin * H, W * (1 - 2 * lim.margin), H * (1 - 2 * lim.margin))
  ctx.setLineDash([])
  for (const lm of poses) {
    ctx.strokeStyle = 'rgba(255,255,255,0.7)'
    ctx.lineWidth = 2 * u
    for (const [a, b] of BONES) {
      const pa = px(lm[a])
      const pb = px(lm[b])
      ctx.beginPath()
      ctx.moveTo(pa.x, pa.y)
      ctx.lineTo(pb.x, pb.y)
      ctx.stroke()
    }
    lm.forEach((p, i) => {
      const q = px(p)
      ctx.fillStyle = failed.has(i) ? '#ef4444' : checked.has(i) ? '#22c55e' : 'rgba(255,255,255,0.55)'
      ctx.beginPath()
      ctx.arc(q.x, q.y, (checked.has(i) ? 5 : 3) * u, 0, Math.PI * 2)
      ctx.fill()
    })
  }
  // status line
  const { w: fw, h: fh } = rotatedSize(v.videoWidth, v.videoHeight, rotation)
  const lines = [
    `rule: ${framing?.rule ?? '-'}${framing?.failed.length ? `  failing points: ${framing.failed.join(',')}` : ''}`,
    `camera ${v.videoWidth}x${v.videoHeight}  rotation ${rotation}  frame ${fw}x${fh}  people ${poses.length}`,
    `margin ${lim.margin}  min visibility ${lim.min_visibility}`,
  ]
  ctx.font = `${12 * u}px monospace`
  ctx.fillStyle = 'rgba(0,0,0,0.65)'
  ctx.fillRect(0, 0, W, (lines.length * 16 + 8) * u)
  ctx.fillStyle = framing?.ok ? '#86efac' : '#fca5a5'
  lines.forEach((l, i) => ctx.fillText(l, 8 * u, (18 + i * 16) * u))
  ctx.restore()
}
