// Vercel Blob client-upload tokens for the admin panel (hosted mode).
//
// The admin's browser uploads product photos and ad files straight to Vercel Blob (files up to
// 100 MB never pass through a function, which is limited to 4.5 MB per request). Before each upload
// it asks this function for a short-lived token. The Python SDK cannot make these tokens, so this
// one small Node.js function sits next to api/index.py.
//
// Only a signed-in admin gets a token: the same session cookie the Python API sets (see
// backend/app/admin.py: HMAC-SHA256, key derived from ADMIN_PASSWORD), plus the X-Admin-Request
// header. What may be uploaded is decided here, not by the browser:
//   products/...  JPG, PNG or WebP, up to 15 MB
//   ads/...       MP4 video up to 100 MB, or JPG, PNG, WebP up to 15 MB
// Every file gets a random suffix (never overwritten). The browser then tells the Python API the
// file's URL; no upload-completed callback is used.
import { createHmac, timingSafeEqual } from 'node:crypto'
import { handleUpload } from '@vercel/blob/client'

const COOKIE = 'kiosk_admin'
const MB = 1024 * 1024
const IMAGES = ['image/jpeg', 'image/png', 'image/webp']

export const RULES = {
  products: { types: IMAGES, max: 15 * MB },
  ads: { types: [...IMAGES, 'video/mp4'], max: 100 * MB },
}

function cookieValue(header, name) {
  for (const part of (header || '').split(';')) {
    const [k, ...v] = part.trim().split('=')
    if (k === name) return v.join('=')
  }
  return null
}

export function sessionOk(value, password = process.env.ADMIN_PASSWORD || '', now = Date.now() / 1000) {
  if (!value || !password) return false
  const parts = value.split('.')
  if (parts.length !== 3 || !/^\d+$/.test(parts[0])) return false
  const key = createHmac('sha256', password).update('kiosk-admin-session-v1').digest()
  const want = Buffer.from(createHmac('sha256', key).update(`${parts[0]}.${parts[1]}`).digest('hex'))
  const got = Buffer.from(parts[2])
  return want.length === got.length && timingSafeEqual(want, got) && Number(parts[0]) > now
}

export function rulesFor(pathname) {
  const top = String(pathname).split('/')[0]
  if (!Object.hasOwn(RULES, top) || pathname.includes('..') || pathname.length > 200) return null
  return RULES[top]
}

export async function POST(request) {
  if (request.headers.get('x-admin-request') !== '1' || !sessionOk(cookieValue(request.headers.get('cookie'), COOKIE))) {
    return Response.json({ error: 'not signed in' }, { status: 401 })
  }
  let body
  try {
    body = await request.json()
  } catch {
    return Response.json({ error: 'bad request' }, { status: 400 })
  }
  if (body?.type !== 'blob.generate-client-token') {
    return Response.json({ error: 'only token requests are accepted' }, { status: 400 })
  }
  try {
    const result = await handleUpload({
      body,
      request,
      onBeforeGenerateToken: async (pathname) => {
        const rules = rulesFor(pathname)
        if (!rules) throw new Error('uploads go to products/ or ads/ only')
        return {
          allowedContentTypes: rules.types,
          maximumSizeInBytes: rules.max,
          addRandomSuffix: true,
          validUntil: Date.now() + 30 * 60 * 1000,
        }
      },
    })
    return Response.json(result)
  } catch (e) {
    return Response.json({ error: e instanceof Error ? e.message : 'upload refused' }, { status: 400 })
  }
}
