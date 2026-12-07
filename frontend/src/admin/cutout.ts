/**
 * Product photo cleaning in the owner's browser: MediaPipe Interactive Segmenter "MagicTouch"
 * (Google, Apache-2.0, trained on Google's own data; see public/mediapipe/NOTICE.md).
 *
 * It cuts out the object under one point. By default the point is the centre of the photo; the owner
 * can tap elsewhere if the cut is wrong. The result matches what the PC's prep does
 * (backend/app/imaging/product_prep.py): the product on white, trimmed, centred in a 1024 px square
 * with 8% margin, JPEG. The photo never leaves the browser for this.
 *
 * Automatic (no-tap) models were not used: none had a licence clearly allowing commercial use
 * (checked 2026-12-07: U2-Net, ISNet, BiRefNet, BEN2, img.ly, BRIA).
 */
import { FilesetResolver, InteractiveSegmenterLegacy } from '@mediapipe/tasks-vision'

const MODEL_URL = '/mediapipe/magic_touch.tflite'
const CACHE = 'kiosk-admin-models-v1'
const MAX_SIDE = 1600       // work size: plenty for a 1024 px result
const OUT_SIZE = 1024
const MARGIN = 0.08

export type Progress = (loaded: number, total: number) => void

/** Download the model once (cached in the browser), reporting progress. */
async function modelBytes(onProgress?: Progress): Promise<Uint8Array> {
  const cache = 'caches' in window ? await caches.open(CACHE) : null
  const hit = await cache?.match(MODEL_URL)
  if (hit) {
    const buf = new Uint8Array(await hit.arrayBuffer())
    onProgress?.(buf.length, buf.length)
    return buf
  }
  const r = await fetch(MODEL_URL)
  if (!r.ok || !r.body) throw new Error(`model download failed (${r.status})`)
  const total = Number(r.headers.get('content-length')) || 6_227_884
  const reader = r.body.getReader()
  const parts: Uint8Array[] = []
  let loaded = 0
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    parts.push(value)
    loaded += value.length
    onProgress?.(loaded, total)
  }
  const buf = new Uint8Array(loaded)
  let at = 0
  for (const p of parts) {
    buf.set(p, at)
    at += p.length
  }
  await cache?.put(MODEL_URL, new Response(buf, { headers: { 'content-type': 'application/octet-stream' } }))
  return buf
}

let loading: Promise<InteractiveSegmenterLegacy> | null = null

export function isModelCached(): Promise<boolean> {
  if (!('caches' in window)) return Promise.resolve(false)
  return caches.open(CACHE).then((c) => c.match(MODEL_URL)).then(Boolean)
}

export function getSegmenter(onProgress?: Progress): Promise<InteractiveSegmenterLegacy> {
  loading ??= (async () => {
    const [vision, model] = await Promise.all([FilesetResolver.forVisionTasks('/mediapipe/wasm'), modelBytes(onProgress)])
    return InteractiveSegmenterLegacy.createFromOptions(vision, {
      baseOptions: { modelAssetBuffer: model, delegate: 'CPU' },
      outputConfidenceMasks: true,
      outputCategoryMask: false,
    })
  })()
  loading.catch(() => {
    loading = null
  })
  return loading
}

/** The photo drawn at work size. */
export async function loadPhoto(file: Blob): Promise<HTMLCanvasElement> {
  const bmp = await createImageBitmap(file)
  const k = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height))
  const c = document.createElement('canvas')
  c.width = Math.round(bmp.width * k)
  c.height = Math.round(bmp.height * k)
  const g = c.getContext('2d')!
  g.fillStyle = '#fff' // transparent PNGs: white, like the kiosk's product photos
  g.fillRect(0, 0, c.width, c.height)
  g.drawImage(bmp, 0, 0, c.width, c.height)
  bmp.close()
  return c
}

export type Cutout = { blob: Blob; url: string; coverage: number }

const smooth = (v: number) => (v <= 0.3 ? 0 : v >= 0.7 ? 1 : ((v - 0.3) / 0.4) ** 2 * (3 - 2 * ((v - 0.3) / 0.4)))

/** Cut out the object under (x, y) (0..1 of the photo) and put it on white, square, 1024 px. */
export async function cutOut(photo: HTMLCanvasElement, x: number, y: number, onProgress?: Progress): Promise<Cutout> {
  const seg = await getSegmenter(onProgress)
  const res = seg.segment(photo, { keypoint: { x, y } })
  const masks = res.confidenceMasks ?? []
  if (!masks.length) throw new Error('no mask')
  // The mask for "the object under the point": the one that is high at the point.
  const pick = masks
    .map((m) => ({ m, a: m.getAsFloat32Array() }))
    .map((o) => ({ ...o, at: o.a[Math.min(o.m.height - 1, Math.floor(y * o.m.height)) * o.m.width + Math.min(o.m.width - 1, Math.floor(x * o.m.width))] }))
    .sort((p, q) => q.at - p.at)[0]
  const mw = pick.m.width
  const mh = pick.m.height
  const conf = pick.a.slice()
  masks.forEach((m) => m.close())

  const w = photo.width
  const h = photo.height
  const src = photo.getContext('2d')!.getImageData(0, 0, w, h)
  const d = src.data
  let x0 = w, y0 = h, x1 = -1, y1 = -1, on = 0
  for (let py = 0; py < h; py++) {
    const my = Math.min(mh - 1, Math.floor((py * mh) / h))
    for (let px = 0; px < w; px++) {
      const a = smooth(conf[my * mw + Math.min(mw - 1, Math.floor((px * mw) / w))])
      const i = (py * w + px) * 4
      d[i] = d[i] * a + 255 * (1 - a)
      d[i + 1] = d[i + 1] * a + 255 * (1 - a)
      d[i + 2] = d[i + 2] * a + 255 * (1 - a)
      if (a > 0.5) {
        on++
        if (px < x0) x0 = px
        if (px > x1) x1 = px
        if (py < y0) y0 = py
        if (py > y1) y1 = py
      }
    }
  }
  const coverage = on / (w * h)
  if (x1 < 0 || coverage < 0.01) throw new Error('nothing found at that point')

  const cut = document.createElement('canvas')
  cut.width = w
  cut.height = h
  cut.getContext('2d')!.putImageData(src, 0, 0)
  const bw = x1 - x0 + 1
  const bh = y1 - y0 + 1
  const side = Math.max(bw, bh)
  const full = side / (1 - 2 * MARGIN)
  const out = document.createElement('canvas')
  out.width = OUT_SIZE
  out.height = OUT_SIZE
  const g = out.getContext('2d')!
  g.fillStyle = '#fff'
  g.fillRect(0, 0, OUT_SIZE, OUT_SIZE)
  const k = OUT_SIZE / full
  g.imageSmoothingQuality = 'high'
  g.drawImage(cut, x0, y0, bw, bh, (OUT_SIZE - bw * k) / 2, (OUT_SIZE - bh * k) / 2, bw * k, bh * k)
  const blob = await new Promise<Blob>((ok, fail) => out.toBlob((b) => (b ? ok(b) : fail(new Error('encode failed'))), 'image/jpeg', 0.9))
  return { blob, url: URL.createObjectURL(blob), coverage }
}
