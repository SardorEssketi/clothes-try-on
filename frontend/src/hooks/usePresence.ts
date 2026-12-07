/**
 * Hosted kiosk: keeps the camera open and watches for people (thresholds in lib/presence.ts).
 *
 * - mode 'ads': calls `onWake` once somebody has stood close enough for long enough.
 * - mode 'active': calls `onAway` after PRESENCE.awayS with nobody in the frame and no touch,
 *   unless `hold` is set (a photo is being made, or staff are in the settings).
 *
 * The camera picture is never shown here and nothing is uploaded. `status` is 'unavailable' when
 * the camera or the pose model cannot be used; the app then falls back to the touch timer.
 */
import { useEffect, useRef, useState } from 'react'

import { drawRotated, rotatedSize, type CameraSettings } from '@/lib/camera'
import type { Point } from '@/lib/framing'
import { getPoseLandmarker, poseTimestamp } from '@/lib/pose'
import { PRESENCE, PRESENCE_DEBUG, read, recentPoses, type Reading } from '@/lib/presence'
import { acquireCamera } from '@/lib/sharedCamera'

export type PresenceStatus = 'starting' | 'ok' | 'unavailable'

export function usePresence({
  enabled,
  camera,
  mode,
  hold,
  onWake,
  onAway,
}: {
  enabled: boolean
  camera: CameraSettings | undefined
  mode: 'ads' | 'active'
  hold: boolean
  onWake: () => void
  onAway: () => void
}) {
  const [status, setStatus] = useState<PresenceStatus>('starting')
  const debugCanvas = useRef<HTMLCanvasElement>(null)
  const props = useRef({ mode, hold, onWake, onAway })
  props.current = { mode, hold, onWake, onAway }
  const state = useRef({ lastSeen: performance.now(), closeSince: null as number | null, lastClose: 0, mode })

  // Leaving or entering the ads starts the timers afresh.
  useEffect(() => {
    const s = state.current
    s.mode = mode
    s.lastSeen = performance.now()
    s.closeSince = null
  }, [mode])

  // A touch anywhere counts as somebody being there.
  useEffect(() => {
    if (!enabled) return
    const touch = () => (state.current.lastSeen = performance.now())
    window.addEventListener('pointerdown', touch, { capture: true })
    return () => window.removeEventListener('pointerdown', touch, { capture: true })
  }, [enabled])

  // Reopen only when the device or its rotation changes (the config is refetched every minute).
  const camRef = useRef(camera)
  camRef.current = camera
  const camKey = camera ? [camera.device_id, camera.device_label, camera.rotation].join('|') : ''

  useEffect(() => {
    const camera = camRef.current
    if (!enabled || !camera || !navigator.mediaDevices) {
      if (enabled) setStatus('unavailable')
      return
    }
    let alive = true
    let timer: ReturnType<typeof setTimeout> | undefined
    // Switched on just now (or the camera changed): the away timer starts from here.
    state.current.lastSeen = performance.now()
    state.current.closeSince = null
    const lease = acquireCamera(camera)
    const video = document.createElement('video')
    video.muted = true
    video.playsInline = true
    // In the page (not detached) so the browser keeps decoding frames, but never visible.
    Object.assign(video.style, { position: 'fixed', left: '0', top: '0', width: '2px', height: '2px', opacity: '0', pointerEvents: 'none' })
    document.body.appendChild(video)
    const small = document.createElement('canvas')

    const tick = (landmarker: Awaited<ReturnType<typeof getPoseLandmarker>>) => {
      if (!alive) return
      timer = setTimeout(() => tick(landmarker), 1000 / PRESENCE.fps)
      const now = performance.now()
      let poses: Point[][] = []
      let aspect = 9 / 16
      const fed = recentPoses(600) // the camera screen is detecting already: use its result
      if (fed) {
        poses = fed.poses
        aspect = fed.aspect
      } else if (video.videoWidth && video.readyState >= 2) {
        const { w: fw, h: fh } = rotatedSize(video.videoWidth, video.videoHeight, camera.rotation)
        const k = PRESENCE.detectSide / Math.max(fw, fh)
        const w = Math.round(fw * k)
        const h = Math.round(fh * k)
        if (small.width !== w || small.height !== h) Object.assign(small, { width: w, height: h })
        drawRotated(small.getContext('2d')!, video, camera.rotation)
        try {
          poses = landmarker.detectForVideo(small, poseTimestamp()).landmarks as Point[][]
        } catch {
          poses = []
        }
        aspect = fw / fh
      } else return

      const r = read(poses)
      const s = state.current
      const p = props.current
      if (r.anyone || p.hold) s.lastSeen = now
      if (s.mode === 'ads') {
        if (r.shoulders >= PRESENCE.wakeShoulders) {
          s.lastClose = now
          s.closeSince ??= now
          if (now - s.closeSince >= PRESENCE.wakeHoldS * 1000) {
            s.closeSince = null
            p.onWake()
          }
        } else if (s.closeSince !== null && now - s.lastClose > PRESENCE.wakeGraceS * 1000) s.closeSince = null
      } else if (!p.hold && now - s.lastSeen >= PRESENCE.awayS * 1000) {
        s.lastSeen = now
        p.onAway()
      }
      if (PRESENCE_DEBUG) drawDebug(debugCanvas.current, fed ? null : small, aspect, r, s, now)
    }

    Promise.all([lease.camera, getPoseLandmarker()])
      .then(([cam, landmarker]) => {
        if (!alive) return
        video.srcObject = cam.stream
        void video.play().catch(() => undefined)
        setStatus('ok')
        tick(landmarker)
      })
      .catch(() => alive && setStatus('unavailable'))

    return () => {
      alive = false
      clearTimeout(timer)
      video.srcObject = null
      video.remove()
      lease.release()
    }
  }, [enabled, camKey])

  return { status, debugCanvas }
}

/** `?debug=1`: the small frame the check sees, the closest person's box and shoulders, the numbers. */
function drawDebug(
  c: HTMLCanvasElement | null,
  frame: HTMLCanvasElement | null,
  aspect: number,
  r: Reading,
  s: { lastSeen: number; closeSince: number | null; mode: 'ads' | 'active' },
  now: number,
) {
  if (!c) return
  const W = 320
  const H = Math.round(W / aspect)
  const pad = 118
  if (c.width !== W || c.height !== H + pad) Object.assign(c, { width: W, height: H + pad })
  const g = c.getContext('2d')!
  g.fillStyle = '#111'
  g.fillRect(0, 0, W, H + pad)
  if (frame) g.drawImage(frame, 0, 0, W, H)
  else {
    g.fillStyle = '#666'
    g.font = '14px sans-serif'
    g.fillText('(using the camera screen detection)', 10, 22)
  }
  const close = r.shoulders >= PRESENCE.wakeShoulders
  if (r.box) {
    g.strokeStyle = close ? '#22c55e' : '#f59e0b'
    g.lineWidth = 3
    g.strokeRect(r.box.x * W, r.box.y * H, r.box.w * W, r.box.h * H)
  }
  if (r.shoulderPts) {
    const [a, b] = r.shoulderPts
    g.strokeStyle = '#38bdf8'
    g.lineWidth = 4
    g.beginPath()
    g.moveTo(a.x * W, a.y * H)
    g.lineTo(b.x * W, b.y * H)
    g.stroke()
  }
  // The wake width, as a ruler under the picture.
  g.fillStyle = '#38bdf8'
  g.fillRect((W * (1 - PRESENCE.wakeShoulders)) / 2, H - 6, W * PRESENCE.wakeShoulders, 4)
  g.fillStyle = '#fff'
  g.font = '15px ui-monospace, monospace'
  const held = s.closeSince === null ? 0 : (now - s.closeSince) / 1000
  const away = (now - s.lastSeen) / 1000
  const lines = [
    `mode ${s.mode.toUpperCase()}   person ${r.anyone ? 'yes' : 'no'}`,
    `shoulders ${(r.shoulders * 100).toFixed(0)}% (wake >= ${PRESENCE.wakeShoulders * 100}%)`,
    s.mode === 'ads' ? `close for ${held.toFixed(1)} / ${PRESENCE.wakeHoldS} s` : `nobody for ${away.toFixed(1)} / ${PRESENCE.awayS} s`,
    `checks ${PRESENCE.fps}/s, nothing uploaded`,
  ]
  lines.forEach((l, i) => g.fillText(l, 10, H + 24 + i * 24))
}
