import { useRef } from 'react'

import { TopBar } from '@/components/TopBar'
import { AnimatedMarqueeHero } from '@/components/ui/hero-marquee'
import { t, type Lang } from '@/i18n/strings'

/** Attract loop. Tapping anywhere starts: straight to the catalog (no consent dialog, user decision 2026-12-04). */
export function Attract({
  lang,
  onLang,
  images,
  onStart,
  onSettings,
}: {
  lang: Lang
  onLang: (l: Lang) => void
  images: string[]
  onStart: () => void
  /** Staff: press and hold the top-left corner for 3 s. */
  onSettings: () => void
}) {
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const cancel = () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
  }
  return (
    <div className="relative h-full">
      <AnimatedMarqueeHero
        tagline={t('attract.tagline', lang)}
        title={t('attract.title', lang)}
        description={t('attract.subtitle', lang)}
        ctaText={t('attract.cta', lang)}
        images={images}
        onStart={onStart}
      />
      {/* Hidden: hold this invisible corner for 3 s to open the settings screen. */}
      <div
        aria-hidden="true"
        className="absolute left-0 top-0 z-30 size-[160px]"
        onPointerDown={(e) => {
          e.stopPropagation()
          cancel()
          timer.current = setTimeout(onSettings, 3000)
        }}
        onPointerUp={cancel}
        onPointerLeave={cancel}
        onPointerCancel={cancel}
        onClick={(e) => e.stopPropagation()}
      />
      <div className="absolute inset-x-0 top-0 z-20">
        <TopBar lang={lang} onLang={onLang} />
      </div>
    </div>
  )
}
