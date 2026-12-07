// Copies the MediaPipe Tasks Vision WASM runtime from node_modules into public/ so the kiosk
// loads it from its own server (works offline, nothing fetched from a CDN). Runs before dev/build.
import { cpSync, mkdirSync } from 'node:fs'

const src = new URL('../node_modules/@mediapipe/tasks-vision/wasm/', import.meta.url)
const dst = new URL('../public/mediapipe/wasm/', import.meta.url)
mkdirSync(dst, { recursive: true })
cpSync(src, dst, { recursive: true })
console.log('MediaPipe WASM copied to public/mediapipe/wasm')
