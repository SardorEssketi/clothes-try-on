/**
 * Camera access: the chosen device at the highest resolution it offers, and rotation for a
 * webcam mounted sideways. Everything stays in the browser.
 */
import type { Rect } from '@/lib/framing'

export type Rotation = 0 | 90 | 270

export interface CameraSettings {
  device_id: string
  device_label: string
  rotation: Rotation
  mirror: boolean
}

export interface OpenCamera {
  stream: MediaStream
  label: string
  deviceId: string
  width: number
  height: number
}

async function open(deviceId?: string): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
      width: { ideal: 4096 },
      height: { ideal: 2160 },
      frameRate: { ideal: 30 },
    },
  })
}

/** Open the configured camera (by id, then by name, then the default) at its highest resolution. */
export async function openCamera(cfg: Pick<CameraSettings, 'device_id' | 'device_label'>): Promise<OpenCamera> {
  let stream: MediaStream | null = null
  if (cfg.device_id) stream = await open(cfg.device_id).catch(() => null)
  if (!stream && cfg.device_label) {
    const devices = await listCameras()
    const match = devices.find((d) => d.label === cfg.device_label)
    if (match) stream = await open(match.deviceId).catch(() => null)
  }
  if (!stream) stream = await open()

  // Ask for the largest size the camera reports (the "ideal" above can stop short).
  const track = stream.getVideoTracks()[0]
  const caps = track.getCapabilities?.()
  if (caps?.width?.max && caps?.height?.max) {
    await track.applyConstraints({ width: { ideal: caps.width.max }, height: { ideal: caps.height.max } }).catch(() => undefined)
  }
  const s = track.getSettings()
  return { stream, label: track.label, deviceId: s.deviceId ?? '', width: s.width ?? 0, height: s.height ?? 0 }
}

export async function listCameras(): Promise<MediaDeviceInfo[]> {
  return (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput')
}

/** Frame size after rotation. */
export function rotatedSize(vw: number, vh: number, rotation: Rotation): { w: number; h: number } {
  return rotation === 0 ? { w: vw, h: vh } : { w: vh, h: vw }
}

/**
 * Draw the part `src` (normalised, in rotated-frame coordinates) of the video, rotated, into the
 * whole of `ctx`'s canvas. `mirror` flips the result horizontally (preview only).
 */
export function drawRotated(
  ctx: CanvasRenderingContext2D,
  video: HTMLVideoElement,
  rotation: Rotation,
  src: Rect = { x: 0, y: 0, w: 1, h: 1 },
  mirror = false,
) {
  const { width: cw, height: ch } = ctx.canvas
  const { w: fw, h: fh } = rotatedSize(video.videoWidth, video.videoHeight, rotation)
  // Scale so that the source rectangle fills the canvas.
  const sx = cw / (src.w * fw)
  const sy = ch / (src.h * fh)
  ctx.save()
  ctx.setTransform(1, 0, 0, 1, 0, 0)
  if (mirror) {
    ctx.translate(cw, 0)
    ctx.scale(-1, 1)
  }
  ctx.scale(sx, sy)
  ctx.translate(-src.x * fw, -src.y * fh)
  // Now in rotated-frame pixel space (fw x fh). Rotate the video into it.
  if (rotation === 90) {
    ctx.translate(fw, 0)
    ctx.rotate(Math.PI / 2)
  } else if (rotation === 270) {
    ctx.translate(0, fh)
    ctx.rotate(-Math.PI / 2)
  }
  ctx.drawImage(video, 0, 0)
  ctx.restore()
}
