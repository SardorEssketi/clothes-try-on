import { Camera as CameraIcon } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'

import { CameraView, type CameraStatus, type CameraViewHandle, type PoseState } from '@/components/CameraView'
import { TopBar } from '@/components/TopBar'
import { AnimateDigits } from '@/components/ui/animate-digits'
import { t, type Lang, type StringKey } from '@/i18n/strings'
import { api, type KioskConfig } from '@/lib/api'
import { pickBest, sharpness, type BurstFrame, type Framing, type Need } from '@/lib/framing'
import { cn } from '@/lib/utils'

/** Burst: this many frames, this far apart; the best framed, sharpest one is kept. */
const BURST_FRAMES = 5
const BURST_GAP_MS = 120

/**
 * Body outline in a 200x300 viewBox (same 2:3 as the photo). A visual guide only: the check does
 * not require matching it (the photo crop follows the person).
 */
const HEAD = { cx: 100, cy: 40, rx: 20, ry: 25 }
const BODY_PATH =
  'M88 66 L112 66 L114 76 Q138 80 146 92 L156 168 Q157 176 150 177 L144 176 L134 112 ' +
  'L134 180 L128 286 Q127 290 122 290 L110 290 Q105 290 105 285 L101 192 L99 192 L95 285 ' +
  'Q95 290 90 290 L78 290 Q73 290 72 286 L66 180 L66 112 L56 176 L50 177 Q43 176 44 168 ' +
  'L54 92 Q62 80 86 76 Z'

export function Camera({
  lang,
  onLang,
  onBack,
  config,
  need,
  allowTestPhoto,
  onCaptured,
}: {
  lang: Lang
  onLang: (l: Lang) => void
  onBack: () => void
  config: KioskConfig
  /** How much of the body the selected outfit needs (lib/framing needFor). */
  need: Need
  allowTestPhoto: boolean
  onCaptured: (photo: Blob) => void
}) {
  const view = useRef<CameraViewHandle>(null)
  const [status, setStatus] = useState<CameraStatus>('loading')
  const [poseState, setPoseState] = useState<PoseState>('loading')
  const [framing, setFraming] = useState<Framing | null>(null)
  const [count, setCount] = useState<number | null>(null)
  const [flash, setFlash] = useState(false)
  const [message, setMessage] = useState<StringKey | null>(null)
  const holdS = config.framing.hold_s

  const ready = status === 'ready'
  const checking = ready && poseState === 'ready'
  const framedOk = poseState !== 'ready' || framing?.ok === true
  // Hands-free: framed for `hold_s` and nothing else going on -> the 3-2-1 starts by itself.
  const holding = checking && holdS > 0 && count === null && !message && framing?.ok === true

  // One hint at a time: the first failing rule.
  const hint: StringKey =
    message ??
    (status === 'loading' || poseState === 'loading'
      ? 'camera.hint.loading'
      : poseState === 'unavailable'
        ? 'camera.title'
        : framing?.ok
          ? holding
            ? 'camera.hint.autoStart'
            : 'camera.hint.ok'
          : (framing?.hint ?? 'camera.hint.person'))

  useEffect(() => {
    if (!holding) return
    const id = setTimeout(() => setCount(config.countdown_s), holdS * 1000)
    return () => clearTimeout(id)
  }, [holding, holdS, config.countdown_s])

  // Stepped out of the frame during the countdown: stop; it restarts once framed again.
  const outOfFrame = checking && framing?.ok === false
  useEffect(() => {
    if (outOfFrame && count !== null && count > 0) setCount(null)
  }, [outOfFrame, count])

  useEffect(() => {
    if (count === null) return
    if (count === 0) {
      void capture()
      return
    }
    const id = setTimeout(() => setCount(count - 1), 1000)
    return () => clearTimeout(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [count])

  /** Burst of BURST_FRAMES frames; keep the best framed, sharpest one. Frames stay in memory only. */
  async function capture() {
    const scored: BurstFrame[] = []
    const canvases: HTMLCanvasElement[] = []
    for (let i = 0; i < BURST_FRAMES; i++) {
      if (i) await new Promise((r) => setTimeout(r, BURST_GAP_MS))
      const g = view.current?.grab()
      if (!g) continue
      // No pose model: framing not checked.
      const f: Framing = g.framing ?? { ok: true, rule: 'ok', hint: null, checked: [], failed: [] }
      canvases.push(g.canvas)
      scored.push({ framing: f, sharpness: sharpness(g.canvas) })
    }
    const best = pickBest(scored)
    if (best < 0) {
      setCount(null)
      setMessage(scored.find((f) => f.framing.hint)?.framing.hint ?? 'camera.retake')
      setTimeout(() => setMessage(null), 3000)
      return
    }
    setFlash(true)
    canvases[best].toBlob((b) => b && onCaptured(b), 'image/jpeg', 0.92)
  }

  async function useTestPhoto(name: 'man' | 'woman') {
    onCaptured(await api.testPhoto(name))
  }

  const failed = status === 'failed'

  return (
    <div className="flex h-full flex-col">
      <TopBar lang={lang} onLang={onLang} onBack={count === null ? onBack : undefined} />

      <div className="px-gap-lg pt-gap">
        {/* The one hint, large. */}
        <h1
          aria-live="polite"
          className={cn(
            'flex min-h-[2.3em] items-end text-title font-semibold transition-colors',
            framing?.ok && !message ? 'text-accent' : 'text-foreground',
          )}
        >
          {t(hint, lang)}
        </h1>
        <div className="mt-gap-sm h-3 overflow-hidden rounded-full bg-muted" aria-hidden="true">
          {holding && (
            <motion.div
              className="h-full rounded-full bg-accent"
              initial={{ width: '0%' }}
              animate={{ width: '100%' }}
              transition={{ duration: holdS, ease: 'linear' }}
            />
          )}
        </div>
      </div>

      <div className="mt-gap flex min-h-0 flex-1 justify-center px-gap-lg">
        <CameraView
          ref={view}
          camera={config.camera}
          limits={config.framing}
          need={need}
          debug={config.framing.debug_overlay}
          className="aspect-[2/3] h-full max-w-full rounded-3xl"
          onStatus={setStatus}
          onPoseState={setPoseState}
          onFraming={setFraming}
        >
          {!failed && (
            <svg viewBox="0 0 200 300" preserveAspectRatio="xMidYMid meet" className="pointer-events-none absolute inset-0 size-full">
              <g
                fill="none"
                stroke={framing?.ok ? 'var(--accent)' : 'var(--overlay-guide)'}
                strokeWidth="1.2"
                strokeDasharray="5 4"
                strokeLinejoin="round"
                opacity="0.8"
              >
                <ellipse {...HEAD} />
                <path d={BODY_PATH} />
              </g>
            </svg>
          )}

          <AnimatePresence>
            {count !== null && count > 0 && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="absolute inset-0 flex flex-col items-center justify-center gap-gap text-primary-foreground"
              >
                <span className="text-lead font-medium drop-shadow">{t('camera.getReady', lang)}</span>
                <AnimateDigits value={String(count)} className="text-[280px] font-semibold leading-none drop-shadow-lg" />
              </motion.div>
            )}
          </AnimatePresence>

          <AnimatePresence>
            {flash && (
              <motion.div
                initial={{ opacity: 0.9 }}
                animate={{ opacity: 0 }}
                transition={{ duration: 0.5 }}
                onAnimationComplete={() => setFlash(false)}
                className="absolute inset-0 bg-background"
              />
            )}
          </AnimatePresence>

          {failed && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-gap-lg p-gap-xl text-center text-primary-foreground">
              <CameraIcon className="size-24 opacity-60" />
              <p className="text-lead">{t('camera.unavailable', lang)}</p>
              {allowTestPhoto && (
                <div className="flex flex-col items-center gap-gap">
                  <p className="text-caption opacity-70">{t('camera.testNote', lang)}</p>
                  <div className="flex gap-gap">
                    {(['woman', 'man'] as const).map((n) => (
                      <button
                        key={n}
                        type="button"
                        onClick={() => useTestPhoto(n)}
                        className="h-touch-lg rounded-full bg-primary-foreground px-gap-lg text-body font-medium text-foreground active:scale-95"
                      >
                        {t('camera.testPhoto', lang, { name: n })}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </CameraView>
      </div>

      <div className="flex items-center justify-center gap-gap px-gap-lg py-gap-lg">
        <button
          type="button"
          disabled={!ready || count !== null || !framedOk}
          onClick={() => setCount(config.countdown_s)}
          className="flex h-touch-lg flex-1 items-center justify-center gap-gap-sm rounded-full bg-accent text-lead font-semibold text-accent-foreground transition-transform active:scale-[0.98] disabled:bg-muted disabled:text-muted-foreground"
        >
          <CameraIcon className="size-9" />
          {t('camera.shoot', lang)}
        </button>
        {allowTestPhoto && !failed && (
          <button
            type="button"
            disabled={count !== null}
            onClick={() => useTestPhoto('woman')}
            className="h-touch-lg rounded-full bg-secondary px-gap text-caption font-medium active:scale-95"
          >
            {t('camera.testPhoto', lang, { name: 'woman' })}
          </button>
        )}
      </div>
    </div>
  )
}
