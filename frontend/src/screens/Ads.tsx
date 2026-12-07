/**
 * Hosted kiosk, nobody in front: the ads playlist, full screen, in order and round again.
 * Videos play to the end without sound; images stay for their own duration. The next file is
 * loaded while the current one plays. An empty playlist shows "Stand here to try on".
 * A touch anywhere wakes the kiosk (as does standing close: see hooks/usePresence).
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { motion } from 'motion/react'
import { Footprints } from 'lucide-react'

import { LANGUAGES, t, type Lang } from '@/i18n/strings'
import { adSrc, syncAdCache } from '@/lib/adCache'
import type { AdItem } from '@/lib/api'

/** A video that shows no progress for this long is skipped (broken file, stalled network). */
const STALL_MS = 10000
/** After a file fails, wait this long before the next one (no spinning through a broken list). */
const AFTER_ERROR_MS = 1000

type Slot = AdItem & { n: number; src: string }

export function Ads({ items, lang, onWake }: { items: AdItem[]; lang: Lang; onWake: () => void }) {
  useEffect(() => {
    void syncAdCache(items.map((i) => i.url))
  }, [items])

  return (
    <button type="button" aria-label={t('attract.cta', lang)} onClick={onWake} className="absolute inset-0 block cursor-default bg-black">
      {items.length ? <Player items={items} /> : <StandHere lang={lang} />}
    </button>
  )
}

function Player({ items }: { items: AdItem[] }) {
  const list = useRef(items)
  list.current = items
  const [slot, setSlot] = useState<Slot>(() => ({ ...items[0], n: 0, src: adSrc(items[0].url) }))
  const progress = useRef(performance.now())

  // Next in the current list after the one playing (the list may have changed meanwhile).
  const nextAfter = useCallback((id: string) => {
    const xs = list.current
    return xs[(xs.findIndex((x) => x.id === id) + 1) % xs.length]
  }, [])

  const step = useCallback(
    (s: Slot): Slot => {
      const next = nextAfter(s.id)
      return { ...next, n: s.n + 1, src: adSrc(next.url) }
    },
    [nextAfter],
  )
  const advance = useCallback(() => setSlot(step), [step])
  // A file that cannot play: move on after a pause (only if nothing moved on meanwhile).
  const failed = useCallback(() => {
    const n = slot.n
    setTimeout(() => setSlot((s) => (s.n === n ? step(s) : s)), AFTER_ERROR_MS)
  }, [slot.n, step])

  // Images: their own duration. Videos: skipped if they stop making progress.
  useEffect(() => {
    progress.current = performance.now()
    if (slot.type === 'image') {
      const id = setTimeout(advance, (slot.duration_s ?? 8) * 1000)
      return () => clearTimeout(id)
    }
    const id = setInterval(() => performance.now() - progress.current > STALL_MS && advance(), 1000)
    return () => clearInterval(id)
  }, [slot.n, slot.type, slot.duration_s, advance])

  const upcoming = nextAfter(slot.id)

  return (
    <>
      <motion.div key={slot.n} className="absolute inset-0" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.4 }}>
        {slot.type === 'video' ? (
          <video
            src={slot.src}
            autoPlay
            muted
            playsInline
            preload="auto"
            disablePictureInPicture
            className="size-full object-contain"
            onTimeUpdate={() => (progress.current = performance.now())}
            onEnded={advance}
            onError={failed}
          />
        ) : (
          <img src={slot.src} alt="" draggable={false} className="size-full object-contain" onError={failed} />
        )}
      </motion.div>
      {/* The next file loads while this one plays. */}
      {upcoming.id !== slot.id &&
        (upcoming.type === 'video' ? (
          <video key={`pre-${upcoming.id}`} src={adSrc(upcoming.url)} preload="auto" muted playsInline className="hidden" aria-hidden />
        ) : (
          <img key={`pre-${upcoming.id}`} src={adSrc(upcoming.url)} alt="" className="hidden" aria-hidden />
        ))}
    </>
  )
}

/** No ads yet: invite people closer, in all three languages (nobody has picked one yet). */
function StandHere({ lang }: { lang: Lang }) {
  const others = LANGUAGES.filter((l) => l !== lang)
  return (
    <div className="flex size-full flex-col items-center justify-center gap-gap-lg bg-background px-gap-xl text-center text-foreground">
      <div className="relative mb-gap grid size-[320px] place-items-center">
        <motion.span
          aria-hidden
          className="absolute inset-0 rounded-full bg-accent/15"
          animate={{ scale: [0.85, 1.08, 0.85], opacity: [0.9, 0.4, 0.9] }}
          transition={{ duration: 2.6, repeat: Infinity, ease: 'easeInOut' }}
        />
        <span className="absolute inset-[60px] rounded-full bg-accent/25" aria-hidden />
        <Footprints className="relative size-[120px] text-accent" strokeWidth={1.6} aria-hidden />
      </div>
      <h1 className="max-w-[900px] text-[88px] font-semibold leading-[1.05] tracking-tight text-balance">{t('ads.stand', lang)}</h1>
      <p className="text-lead text-muted-foreground">{t('ads.touch', lang)}</p>
      <div className="mt-gap-lg flex flex-col gap-2 text-[40px] leading-tight text-muted-foreground/80">
        {others.map((l) => (
          <p key={l} lang={l}>
            {t('ads.stand', l)}
          </p>
        ))}
      </div>
    </div>
  )
}
