/**
 * Checks an ad file in the browser before upload: what it is, its size in pixels, its length, and
 * for a video whether it is H.264 (the codec every kiosk browser plays; HEVC/H.265 often does not).
 */
export type MediaInfo = {
  type: 'video' | 'image'
  width: number
  height: number
  duration_s: number | null
  codec: string | null // video: 'h264', 'hevc', 'av1', 'vp9' or null (not found)
  url: string // object URL for the preview
}

export const AD_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp']
export const AD_VIDEO_TYPES = ['video/mp4']
export const MAX_VIDEO_MB = 100
export const MAX_IMAGE_MB = 15

const FOURCC: Record<string, string> = { avc1: 'h264', avc3: 'h264', hvc1: 'hevc', hev1: 'hevc', av01: 'av1', vp09: 'vp9' }

/** The codec named in the MP4's sample description (searched at the start and the end: the
 *  index sits at either end depending on how the file was exported). */
async function mp4Codec(file: File): Promise<string | null> {
  const span = 8 * 1024 * 1024
  const parts = [file.slice(0, span), file.size > span ? file.slice(file.size - span) : null].filter(Boolean) as Blob[]
  for (const part of parts) {
    const bytes = new Uint8Array(await part.arrayBuffer())
    for (let i = 0; i + 4 <= bytes.length; i++) {
      const c = bytes[i]
      if (c !== 0x61 && c !== 0x68 && c !== 0x76) continue // a, h, v
      const tag = String.fromCharCode(c, bytes[i + 1], bytes[i + 2], bytes[i + 3])
      if (FOURCC[tag]) return FOURCC[tag]
    }
  }
  return null
}

export async function inspectMedia(file: File): Promise<MediaInfo> {
  const url = URL.createObjectURL(file)
  if (AD_IMAGE_TYPES.includes(file.type)) {
    const bmp = await createImageBitmap(file)
    const info = { type: 'image' as const, width: bmp.width, height: bmp.height, duration_s: null, codec: null, url }
    bmp.close()
    return info
  }
  const codec = await mp4Codec(file)
  const v = document.createElement('video')
  v.muted = true
  v.preload = 'metadata'
  v.src = url
  await new Promise<void>((ok, fail) => {
    const t = setTimeout(() => fail(new Error('timeout')), 15000)
    v.onloadedmetadata = () => (clearTimeout(t), ok())
    v.onerror = () => (clearTimeout(t), fail(new Error('this browser cannot play the video')))
  })
  return { type: 'video', width: v.videoWidth, height: v.videoHeight, duration_s: v.duration, codec, url }
}

export const fmtDuration = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`
export const fmtMB = (b: number) => `${(b / 1024 / 1024).toFixed(b < 10 * 1024 * 1024 ? 1 : 0)} MB`
