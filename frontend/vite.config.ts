import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  build: {
    // Two pages: the kiosk (index.html) and the visitor's phone download page (download.html,
    // served by the backend at /r/<token>).
    rolldownOptions: {
      input: {
        main: path.resolve(import.meta.dirname, 'index.html'),
        download: path.resolve(import.meta.dirname, 'download.html'),
      },
    },
  },
  server: {
    port: 5173,
    // Backend (FastAPI) runs on :8000
    // KIOSK_API lets a second copy point at another backend (tests); default :8000
    proxy: { '/api': process.env.KIOSK_API ?? 'http://127.0.0.1:8000', '/r': process.env.KIOSK_API ?? 'http://127.0.0.1:8000' },
  },
})
