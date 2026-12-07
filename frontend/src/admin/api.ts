/** Admin panel API client. Every call sends X-Admin-Request (the server refuses calls without it). */
import { upload } from '@vercel/blob/client'

export type Category = { id: string; labels: Record<string, string> }
export type Meta = {
  categories: Category[]
  genders: Gender[]
  screens: string[]
  /** Suggested product types per category. */
  types: Record<string, string[]>
  blob: boolean
}
export type Gender = 'women' | 'men' | 'unisex'
export type AdminProduct = {
  id: string
  name: string | null
  category: string
  gender: Gender
  type: string | null
  photo_url: string
  original_photo_url: string | null
  colours: string[]
  sizes: string[]
  visible: boolean
  created_at: string
}
export type ProductInput = Omit<AdminProduct, 'id' | 'created_at'>

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : ((detail as { message?: string })?.message ?? `error ${status}`))
    this.status = status
    this.detail = detail
  }
}

/** Called when any request finds the session gone (the app shows the login page). */
let onSignedOut: () => void = () => {}
export const setSignedOutHandler = (f: () => void) => {
  onSignedOut = f
}

async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    credentials: 'same-origin',
    headers: { 'X-Admin-Request': '1', ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) {
    if (r.status === 401 && !url.endsWith('/login')) onSignedOut()
    throw new ApiError(r.status, (data as { detail?: unknown }).detail ?? r.statusText)
  }
  return data as T
}

export const admin = {
  login: (password: string) => call<{ ok: true }>('POST', '/api/admin/login', { password }),
  logout: () => call<{ ok: true }>('POST', '/api/admin/logout'),
  session: () => call<{ ok: true }>('GET', '/api/admin/session'),
  meta: () => call<Meta>('GET', '/api/admin/meta'),
  products: (q: { category?: string; gender?: string } = {}) => {
    const p = new URLSearchParams(Object.entries(q).filter(([, v]) => v) as [string, string][])
    return call<{ products: AdminProduct[] }>('GET', `/api/admin/products${p.size ? `?${p}` : ''}`)
  },
  createProduct: (p: ProductInput) => call<AdminProduct>('POST', '/api/admin/products', p),
  updateProduct: (id: string, p: Partial<ProductInput>) => call<AdminProduct>('PATCH', `/api/admin/products/${encodeURIComponent(id)}`, p),
  deleteProduct: (id: string) => call<{ ok: true }>('DELETE', `/api/admin/products/${encodeURIComponent(id)}`),
}

const EXT: Record<string, string> = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'video/mp4': 'mp4' }

/**
 * Upload a file straight from this browser to Vercel Blob (api/blob-upload.js gives the token after
 * checking the admin session). Returns the file's public URL.
 */
export async function uploadFile(
  file: Blob,
  folder: 'products' | 'ads',
  baseName: string,
  onProgress?: (percent: number) => void,
): Promise<string> {
  const ext = EXT[file.type] ?? 'bin'
  const safe = baseName.toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'file'
  const blob = await upload(`${folder}/${safe}.${ext}`, file, {
    access: 'public',
    handleUploadUrl: '/api/blob-upload',
    headers: { 'X-Admin-Request': '1' },
    contentType: file.type,
    multipart: file.size > 20 * 1024 * 1024,
    onUploadProgress: onProgress ? (e) => onProgress(e.percentage) : undefined,
  })
  return blob.url
}

export type Ad = {
  id: string
  type: 'video' | 'image'
  file_url: string
  /** Images only; videos play to the end. */
  duration_s: number | null
  position: number
  /** Screen codes; empty = every screen. */
  screens: string[]
  created_at: string
}

export const ads = {
  list: () => call<{ ads: Ad[] }>('GET', '/api/admin/ads'),
  create: (a: { type: Ad['type']; file_url: string; duration_s?: number | null; screens: string[] }) => call<Ad>('POST', '/api/admin/ads', a),
  update: (id: string, a: { duration_s?: number; screens?: string[] }) => call<Ad>('PATCH', `/api/admin/ads/${encodeURIComponent(id)}`, a),
  reorder: (ids: string[]) => call<{ ads: Ad[] }>('PUT', '/api/admin/ads/order', { ids }),
  remove: (id: string) => call<{ ok: true }>('DELETE', `/api/admin/ads/${encodeURIComponent(id)}`),
}
