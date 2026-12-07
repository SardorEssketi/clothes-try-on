/**
 * Framing check. Pure functions over MediaPipe Pose landmarks (33 points, normalised 0..1 to the
 * camera frame AFTER rotation), so they can be tested without a camera.
 *
 * Rules (user spec, 2026-12-04):
 *  - the person can stand anywhere: the 2:3 photo crop follows them (autoCrop); the outline is a guide only
 *  - the body points the outfit needs must be inside the photo with a small margin:
 *      shoes -> feet; bottom / one_piece -> down to the ankles; otherwise head to hips
 *  - the head must always be fully visible
 *  - exactly one person
 * The first failing rule gives the one hint the visitor sees.
 *
 * Landmark indices: 0 nose, 2/5 eyes, 9/10 mouth, 11/12 shoulders, 23/24 hips, 25/26 knees,
 * 27/28 ankles, 29/30 heels, 31/32 foot tips.
 */
import type { StringKey } from '@/i18n/strings'

export interface Point {
  x: number
  y: number
  visibility?: number
}

/** A rectangle in normalised frame coordinates (0..1 of the rotated camera frame). */
export interface Rect {
  x: number
  y: number
  w: number
  h: number
}

/** How much of the body the outfit needs to be visible. */
export type Need = 'hips' | 'ankles' | 'feet'

export interface FramingLimits {
  margin: number
  min_visibility: number
}

export type Rule = 'person' | 'onePerson' | 'face' | 'head' | 'hips' | 'ankles' | 'feet' | 'sides' | 'ok'

export interface Framing {
  ok: boolean
  rule: Rule
  hint: StringKey | null
  /** For the debug overlay: which points were checked, and which of them failed. */
  checked: number[]
  failed: number[]
}

const HEAD = [0, 2, 5, 9, 10]
const TORSO = [11, 12, 23, 24]
const LEGS = [25, 26, 27, 28]
const FEET = [29, 30, 31, 32]

/** Outfit categories -> how far down the body must be visible. */
export function needFor(categories: string[]): Need {
  if (categories.includes('shoes')) return 'feet'
  if (categories.includes('bottom') || categories.includes('one_piece')) return 'ankles'
  return 'hips'
}

export function neededPoints(need: Need): number[] {
  return [...HEAD, ...TORSO, ...(need === 'hips' ? [] : LEGS), ...(need === 'feet' ? FEET : [])]
}

/** Estimated top of the head: above the eyes by ~2.2x the eye-to-mouth distance. */
export function headTop(lm: Point[]): Point {
  const eyeY = (lm[2].y + lm[5].y) / 2
  const mouthY = (lm[9].y + lm[10].y) / 2
  const x = (lm[2].x + lm[5].x) / 2
  return { x, y: eyeY - 2.2 * Math.max(mouthY - eyeY, 0.003), visibility: Math.min(lm[2].visibility ?? 1, lm[5].visibility ?? 1) }
}

/** The largest 2:3 (w:h in pixels) crop of a fw x fh frame, as a normalised size. */
export function cropSize(fw: number, fh: number, aspect = 2 / 3): { w: number; h: number } {
  const frame = fw / fh
  return frame > aspect ? { w: (fh * aspect) / fw, h: 1 } : { w: 1, h: fw / aspect / fh }
}

/**
 * Where the photo crop should be: the largest 2:3 window, centred on the person's needed points
 * (or the frame centre when nobody is seen), kept inside the frame.
 */
export function autoCrop(fw: number, fh: number, lm: Point[] | null, need: Need, minVis: number): Rect {
  const { w, h } = cropSize(fw, fh)
  let cx = 0.5
  let cy = 0.5
  if (lm) {
    const pts = [...neededPoints(need).map((i) => lm[i]), headTop(lm)].filter((p) => (p.visibility ?? 1) >= minVis)
    if (pts.length) {
      const xs = pts.map((p) => p.x)
      const ys = pts.map((p) => p.y)
      cx = (Math.min(...xs) + Math.max(...xs)) / 2
      cy = (Math.min(...ys) + Math.max(...ys)) / 2
    }
  }
  const clamp = (v: number, size: number) => Math.min(Math.max(v - size / 2, 0), 1 - size)
  return { x: clamp(cx, w), y: clamp(cy, h), w, h }
}

const BOTTOM_HINT: Record<Need, StringKey> = {
  hips: 'camera.hint.hips',
  ankles: 'camera.hint.ankles',
  feet: 'camera.hint.feet',
}

/** Assess one detection: `poses` in frame coordinates, `crop` = the photo area. */
export function assessFraming(poses: Point[][], crop: Rect, need: Need, limits: FramingLimits): Framing {
  const needed = neededPoints(need)
  const none = { checked: needed, failed: [] as number[] }
  if (poses.length === 0) return { ok: false, rule: 'person', hint: 'camera.hint.person', ...none }
  if (poses.length > 1) return { ok: false, rule: 'onePerson', hint: 'camera.hint.onePerson', ...none }

  const m = limits.margin
  const lm = poses[0].map((p) => ({ x: (p.x - crop.x) / crop.w, y: (p.y - crop.y) / crop.h, visibility: p.visibility }))
  const seen = (p: Point) => (p.visibility ?? 1) >= limits.min_visibility
  const inside = (p: Point) => p.x >= m && p.x <= 1 - m && p.y >= m && p.y <= 1 - m
  const bad = (i: number) => !seen(lm[i]) || !inside(lm[i])
  const failed = needed.filter(bad)

  // Head: all head points seen (else: face the camera), inside, and the estimated top of the head
  // inside too (else: step back).
  if (HEAD.some((i) => !seen(lm[i]))) return { ok: false, rule: 'face', hint: 'camera.hint.face', checked: needed, failed }
  const top = headTop(lm)
  if (HEAD.some(bad) || top.y < m) return { ok: false, rule: 'head', hint: 'camera.hint.head', checked: needed, failed }

  // Something needed is off the left/right edge (the crop could not follow far enough).
  const sideways = failed.filter((i) => seen(lm[i]) && (lm[i].x < m || lm[i].x > 1 - m))
  if (sideways.length) return { ok: false, rule: 'sides', hint: 'camera.hint.centre', checked: needed, failed }

  // Then down the body, in order: hips, ankles, feet.
  if (TORSO.some(bad)) return { ok: false, rule: 'hips', hint: BOTTOM_HINT.hips, checked: needed, failed }
  if (need !== 'hips' && LEGS.some(bad)) return { ok: false, rule: 'ankles', hint: BOTTOM_HINT.ankles, checked: needed, failed }
  if (need === 'feet' && FEET.some(bad)) return { ok: false, rule: 'feet', hint: BOTTOM_HINT.feet, checked: needed, failed }

  return { ok: true, rule: 'ok', hint: null, checked: needed, failed: [] }
}

/**
 * Vertical field of view from one standing person: their real height (m), distance to the camera
 * (m), and how much of the frame height they fill (head top to heels, 0..1).
 */
export function verticalFovDeg(heightM: number, distanceM: number, fillShare: number): number {
  const visibleHeight = heightM / fillShare
  return (2 * Math.atan(visibleHeight / (2 * distanceM)) * 180) / Math.PI
}

/** Distance (m) at which a vertical extent `extentM` fills a view of `vFovDeg`. */
export function distanceFor(extentM: number, vFovDeg: number): number {
  return extentM / (2 * Math.tan((vFovDeg * Math.PI) / 360))
}

/**
 * Sharpness: variance of the Laplacian of a small grayscale copy. Blurred (moving) frames score
 * low. Only relative values within one burst matter.
 */
export function sharpness(canvas: HTMLCanvasElement, sample = 256): number {
  const scale = sample / Math.max(canvas.width, canvas.height)
  const w = Math.max(8, Math.round(canvas.width * scale))
  const h = Math.max(8, Math.round(canvas.height * scale))
  const small = document.createElement('canvas')
  small.width = w
  small.height = h
  const ctx = small.getContext('2d', { willReadFrequently: true })!
  ctx.drawImage(canvas, 0, 0, w, h)
  const { data } = ctx.getImageData(0, 0, w, h)
  const g = new Float32Array(w * h)
  for (let i = 0; i < w * h; i++) g[i] = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2]
  let sum = 0
  let sum2 = 0
  let n = 0
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const i = y * w + x
      const lap = g[i - 1] + g[i + 1] + g[i - w] + g[i + w] - 4 * g[i]
      sum += lap
      sum2 += lap * lap
      n++
    }
  }
  const mean = sum / n
  return sum2 / n - mean * mean
}

export interface BurstFrame {
  framing: Framing
  sharpness: number
}

/** Index of the best burst frame: well framed first, then sharpest; -1 if none is well framed. */
export function pickBest(frames: BurstFrame[]): number {
  let best = -1
  for (let i = 0; i < frames.length; i++) {
    const f = frames[i]
    if (!f.framing.ok) continue
    if (best < 0 || f.sharpness > frames[best].sharpness) best = i
  }
  return best
}
