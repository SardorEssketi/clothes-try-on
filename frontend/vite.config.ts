import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { type Plugin, defineConfig } from 'vite'

/** Content-Security-Policy of the admin page (built page only: the dev server needs inline scripts).
 *  Product photos and ad files come from Vercel Blob; uploads go to vercel.com/api/blob; MediaPipe
 *  (photo cleaning) needs WebAssembly. */
const ADMIN_CSP = [
  "default-src 'self'",
  "script-src 'self' 'wasm-unsafe-eval'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data: https://*.public.blob.vercel-storage.com",
  "media-src 'self' blob: https://*.public.blob.vercel-storage.com",
  "connect-src 'self' https://vercel.com https://*.public.blob.vercel-storage.com",
  "worker-src 'self' blob:",
  "font-src 'self' data:",
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'self'",
].join('; ')

function adminPage(): Plugin {
  return {
    name: 'admin-page',
    // dev: /admin serves admin.html (on Vercel a rewrite does this)
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.url === '/admin' || req.url?.startsWith('/admin?')) req.url = req.url.replace('/admin', '/admin.html')
        next()
      })
    },
    configurePreviewServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.url === '/admin' || req.url?.startsWith('/admin?')) req.url = req.url.replace('/admin', '/admin.html')
        next()
      })
    },
    transformIndexHtml: {
      order: 'post',
      handler(html, ctx) {
        if (!ctx.filename.endsWith('admin.html') || ctx.server) return html
        return html.replace('<meta charset="UTF-8" />', `<meta charset="UTF-8" />
    <meta http-equiv="Content-Security-Policy" content="${ADMIN_CSP}" />`)
      },
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), adminPage()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  build: {
    // Three pages: the kiosk (index.html), the visitor's phone download page (download.html,
    // served by the backend at /r/<token>) and the admin panel (admin.html at /admin, hosted only).
    rolldownOptions: {
      input: {
        main: path.resolve(import.meta.dirname, 'index.html'),
        download: path.resolve(import.meta.dirname, 'download.html'),
        admin: path.resolve(import.meta.dirname, 'admin.html'),
      },
    },
  },
  server: {
    port: 5173,
    // Backend (FastAPI) runs on :8000
    // KIOSK_API lets a second copy point at another backend (tests); default :8000
    proxy: {
      '/api': process.env.KIOSK_API ?? 'http://127.0.0.1:8000',
      '/r': process.env.KIOSK_API ?? 'http://127.0.0.1:8000',
      '/media/': process.env.KIOSK_API ?? 'http://127.0.0.1:8000', // PC: uploaded photos and ads
    },
  },
})
