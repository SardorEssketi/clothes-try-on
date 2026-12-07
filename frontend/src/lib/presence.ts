/**
 * Hosted kiosk: is somebody in front of the screen? Decided in the browser from pose landmarks;
 * no image or landmark leaves the browser.
 *
 * ADS (attract): the ads play. Somebody wakes the kiosk by standing close, which means their
 * shoulders cover at least `wakeShoulders` of the camera frame's width for `wakeHoldS` seconds,
 * or by touching the screen.
 * ACTIVE: the try-on screens. Back to the ads after `awayS` seconds with no person seen at any size
 * and no touch; never while a photo is being made.
 */
import type { Point } from '@/lib/framing'

/** Every ad-mode threshold, in one place. */
export const PRESENCE = {
  /** Shoulder width as a share of the frame width that counts as "standing here". */
  wakeShoulders: 0.25,
  /** How long they must stand that close before the ads stop. */
  wakeHoldS: 1.5,
  /** A gap this short in the detections does not restart the wake timer (a missed frame). */
  wakeGraceS: 0.5,
  /** Back to the ads after this long with nobody in front and no touch. */
  awayS: 15,
  /** Pose checks per second while the ads play (and in the try-on screens). */
  fps: 4,
  /** A landmark counts when the model is at least this sure it is visible. */
  minVisibility: 0.5,
  /** Long side of the small frame the check runs on, in pixels. */
  detectSide: 384,
} as const

const L_SHOULDER = 11
const R_SHOULDER = 12

export interface Reading {
  /** Some person is in the frame, at any size. */
  anyone: boolean
  /** Widest shoulders in the frame as a share of the frame width (0 when none are visible). */
  shoulders: number
  /** Box around the closest person's visible landmarks, normalised (debug overlay). */
  box: { x: number; y: number; w: number; h: number } | null
  /** The closest person's shoulder points (debug overlay). */
  shoulderPts: [Point, Point] | null
}

const seen = (p: Point | undefined) => !!p && (p.visibility ?? 1) >= PRESENCE.minVisibility

export function read(poses: Point[][]): Reading {
  let best: Reading = { anyone: false, shoulders: 0, box: null, shoulderPts: null }
  for (const pose of poses) {
    const visible = pose.filter(seen)
    if (visible.length < 3) continue
    const xs = visible.map((p) => p.x)
    const ys = visible.map((p) => p.y)
    const box = { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) }
    const l = pose[L_SHOULDER]
    const r = pose[R_SHOULDER]
    const both = seen(l) && seen(r)
    const shoulders = both ? Math.abs(l.x - r.x) : 0
    if (!best.anyone || shoulders > best.shoulders) best = { anyone: true, shoulders, box, shoulderPts: both ? [l, r] : null }
  }
  return best
}

/**
 * The camera screen already runs the pose model ten times a second. It drops its result here so
 * the presence check does not run the model a second time on the same frames.
 */
let fed: { at: number; poses: Point[][]; aspect: number } | null = null

export function notePoses(poses: Point[][], aspect: number) {
  fed = { at: performance.now(), poses, aspect }
}

/** Poses from the camera screen no older than `maxAgeMs`, if any. */
export function recentPoses(maxAgeMs: number): { poses: Point[][]; aspect: number } | null {
  return fed && performance.now() - fed.at <= maxAgeMs ? fed : null
}

/** `?debug=1` in the screen's address shows the presence overlay. */
export const PRESENCE_DEBUG = (() => {
  try {
    return new URLSearchParams(window.location.search).get('debug') === '1'
  } catch {
    return false
  }
})()
