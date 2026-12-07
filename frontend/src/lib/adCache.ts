/**
 * Ad files kept on the kiosk (Cache API), so a video is downloaded once, not every time it plays:
 * that saves the store's Blob transfer allowance and keeps the ads playing through a short network
 * outage. Blob file names never change (every upload gets a new random name), so a cached file
 * never goes stale; files that leave the playlist are deleted from the cache.
 *
 * Until a file is in the cache, it plays straight from its Blob address.
 */
const CACHE = 'kiosk-ads-v1'
const local = new Map<string, string>() // Blob URL -> object URL of the cached copy
let wanted: string[] = []
let running: Promise<void> | null = null

/** What to put in src for an ad: the cached copy if there is one, else the Blob address. */
export function adSrc(url: string): string {
  return local.get(url) ?? url
}

export function isCached(url: string): boolean {
  return local.has(url)
}

/** Make the cache match the playlist (in the background, one file at a time). */
export function syncAdCache(urls: string[]): Promise<void> {
  wanted = urls
  running ??= run().finally(() => (running = null))
  return running
}

async function run() {
  if (!('caches' in window)) return
  const cache = await caches.open(CACHE)
  let done: string[] | null = null
  while (done !== wanted) {
    const want = (done = wanted)
    for (const req of await cache.keys()) if (!want.includes(req.url)) await cache.delete(req)
    for (const [url, obj] of local)
      if (!want.includes(url)) {
        URL.revokeObjectURL(obj)
        local.delete(url)
      }
    for (const url of want) {
      if (local.has(url)) continue
      try {
        let res = await cache.match(url)
        if (!res) {
          const got = await fetch(url, { mode: 'cors', credentials: 'omit' })
          if (!got.ok) continue
          await cache.put(url, got)
          res = await cache.match(url)
        }
        if (res) local.set(url, URL.createObjectURL(await res.blob()))
      } catch {
        // offline, refused, or the disk is full: this one plays from the network for now
      }
    }
  }
}
