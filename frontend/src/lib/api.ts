import type { Lang } from '@/i18n/strings'
import type { CameraSettings } from '@/lib/camera'

export type Section = 'men' | 'women' | 'unisex'

export interface SlotConfig {
  id: string
  labels: Record<Lang, string>
  max_items: number
  layer: number
  conflicts: string[]
}

export interface KioskConfig {
  languages: Lang[]
  default_language: Lang
  idle_reset_s: number
  countdown_s: number
  camera: CameraSettings
  framing: FramingSettings
  /** Usual generation time in seconds (median of recent real runs), for the progress bar. */
  expected_generation_s: number
  engine: 'mock' | 'openai'
  /** True when the backend runs hosted (Vercel): every screen then needs a device key. */
  hosted?: boolean
  /** Ads while nobody is there (hosted: always; on the PC: the switch in the settings screen). */
  ad_mode?: boolean
  /** Hosted: this screen's device code (null when the screen has no valid key). Local kiosk: null. */
  device?: string | null
  currency: string
  max_items: number
  slots: SlotConfig[]
}

/** Framing tolerances (config/settings.yaml `framing`); debug_overlay can be changed on the settings screen. */
export interface FramingSettings {
  margin: number
  min_visibility: number
  hold_s: number
  debug_overlay: boolean
}

export interface Product {
  id: string
  name: Record<Lang, string>
  category: string
  subtype: string
  section: Section
  /** null for hosted products (no price is shown). */
  price: number | null
  colours?: string[]
  sizes: string[]
  image_path: string
  image_url: string
}

export interface Notice {
  code: 'replaced_conflict' | 'replaced_same_slot' | 'slot_full' | 'outfit_full' | 'unknown_slot'
  slot: string
  removed: string[]
}

export interface GenerateResult {
  token: string
  url: string
  image_url: string
  expires_at: string
  latency_s: number
  engine: string
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/**
 * Hosted kiosk (Vercel): each screen proves itself with a device code and key. The screen's start
 * address carries them once (/?device=lobby&key=...); they are kept in this browser and removed from
 * the address bar. The local kiosk has no keys and sends nothing.
 */
const DEVICE_STORE = 'kiosk.device'

function readDevice(): { device: string; key: string } | null {
  try {
    const q = new URLSearchParams(window.location.search)
    const device = q.get('device')
    const key = q.get('key')
    if (device && key) {
      localStorage.setItem(DEVICE_STORE, JSON.stringify({ device, key }))
      q.delete('device')
      q.delete('key')
      const rest = q.toString()
      window.history.replaceState(null, '', window.location.pathname + (rest ? `?${rest}` : '') + window.location.hash)
    }
    const saved = localStorage.getItem(DEVICE_STORE)
    return saved ? (JSON.parse(saved) as { device: string; key: string }) : null
  } catch {
    return null
  }
}

const DEVICE = readDevice()

function headers(extra: Record<string, string> = {}): Record<string, string> {
  return DEVICE ? { 'X-Kiosk-Device': DEVICE.device, 'X-Kiosk-Key': DEVICE.key, ...extra } : extra
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`)
  return res.json() as Promise<T>
}

export const api = {
  health: () => fetch('/api/health', { headers: headers() }).then(json<{ ok: boolean; engine: string; profile: string }>),
  config: () => fetch('/api/config', { headers: headers() }).then(json<KioskConfig>),
  catalog: (section?: Section) =>
    fetch(`/api/catalog${section ? `?section=${section}` : ''}`, { headers: headers() }).then(
      json<{ products: Product[]; slots_with_products: string[] }>,
    ),
  outfitAdd: (outfit: string[], product_id: string) =>
    fetch('/api/outfit/add', {
      method: 'POST',
      headers: headers({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ outfit, product_id }),
    }).then(json<{ outfit: string[]; notices: Notice[] }>),
  outfitRemove: (outfit: string[], product_id: string) =>
    fetch('/api/outfit/remove', {
      method: 'POST',
      headers: headers({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ outfit, product_id }),
    }).then(json<{ outfit: string[]; notices: Notice[] }>),
  generate: (photo: Blob, outfit: string[]) => {
    const form = new FormData()
    form.append('photo', photo, 'capture.jpg')
    form.append('outfit', JSON.stringify(outfit))
    return fetch('/api/generate', { method: 'POST', body: form, headers: headers() }).then(json<GenerateResult>)
  },
  saveLocal: (body: { camera: CameraSettings; framing: { debug_overlay: boolean }; ads: { enabled: boolean } }) =>
    fetch('/api/kiosk/local', {
      method: 'PUT',
      headers: headers({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    }).then(json<{ camera: CameraSettings; framing: FramingSettings; ad_mode: boolean }>),
  testPhoto: (name: 'man' | 'woman') =>
    fetch(`/api/dev/test-photo/${name}`, { headers: headers() }).then((r) => {
      if (!r.ok) throw new ApiError(r.status, 'no test photo')
      return r.blob()
    }),
}

/** Hosted: one ad in this screen's playlist. Videos play to the end (duration_s null). */
export interface AdItem {
  id: string
  type: 'video' | 'image'
  url: string
  duration_s: number | null
}

export const playlist = () => fetch('/api/playlist', { headers: headers() }).then(json<{ screen: string; items: AdItem[] }>)
