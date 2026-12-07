/**
 * One camera stream shared by everyone who needs it. The hosted kiosk keeps the camera open all
 * the time (presence detection behind the ads); the camera screen then reuses that same stream
 * instead of opening the device a second time. The stream stops when the last user lets go, so on
 * the PC (one user: the camera screen) it opens and stops exactly as before.
 */
import { openCamera, type CameraSettings, type OpenCamera } from '@/lib/camera'

type Shared = { key: string; camera: Promise<OpenCamera>; users: number }
let shared: Shared | null = null

export interface CameraLease {
  camera: Promise<OpenCamera>
  release(): void
}

const stop = (p: Promise<OpenCamera>) => void p.then((c) => c.stream.getTracks().forEach((t) => t.stop())).catch(() => undefined)

export function acquireCamera(cfg: Pick<CameraSettings, 'device_id' | 'device_label'>): CameraLease {
  const key = `${cfg.device_id}|${cfg.device_label}`
  let entry: Shared
  if (shared && shared.key === key) {
    entry = shared
    entry.users++
  } else if (!shared) {
    entry = shared = { key, camera: openCamera(cfg), users: 1 }
    entry.camera.catch(() => {
      if (shared === entry) shared = null // let the next user try again
    })
  } else {
    // Another device is held (e.g. the settings screen trying a different camera): a stream of its own.
    const own = openCamera(cfg)
    let done = false
    return { camera: own, release: () => void (done || ((done = true), stop(own))) }
  }
  let released = false
  return {
    camera: entry.camera,
    release() {
      if (released) return
      released = true
      if (--entry.users === 0) {
        if (shared === entry) shared = null
        stop(entry.camera)
      }
    },
  }
}
