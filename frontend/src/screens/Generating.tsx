import { motion } from 'motion/react'
import { useEffect, useState } from 'react'

import { ImageGeneration } from '@/components/ui/image-generation'
import { t, type Lang, type StringKey } from '@/i18n/strings'

/**
 * Estimated progress (user decision 2026-12-05): the engine does not report progress, so the bar
 * follows the usual generation time (`expectedS`, the median of recent real runs). It eases toward
 * 95% and never stops moving; when the image arrives (`done`) it jumps to 100%.
 */
export function estimatedProgress(elapsedS: number, expectedS: number): number {
  return 0.95 * (1 - Math.exp((-2 * elapsedS) / Math.max(expectedS, 1))) // ~82% at the usual time
}

const STEPS: { until: number; key: StringKey }[] = [
  { until: 0.12, key: 'generating.step.send' },
  { until: 0.8, key: 'generating.step.create' },
  { until: 1.01, key: 'generating.step.finish' },
]

/** Shown while the engine works. No back button: one generation runs at a time and cannot be abandoned. */
export function Generating({
  lang,
  photoUrl,
  expectedS,
  done,
}: {
  lang: Lang
  photoUrl: string | null
  expectedS: number
  done: boolean
}) {
  const [elapsed, setElapsed] = useState(0)
  useEffect(() => {
    const start = performance.now()
    const id = setInterval(() => setElapsed((performance.now() - start) / 1000), 200)
    return () => clearInterval(id)
  }, [])

  const p = done ? 1 : estimatedProgress(elapsed, expectedS)
  const pct = Math.round(p * 100)
  const step = STEPS.find((s) => p < s.until) ?? STEPS[STEPS.length - 1]

  return (
    <div className="flex h-full flex-col items-center justify-center gap-gap-lg px-gap-xl">
      <h1 className="text-center text-title font-semibold">{t('generating.title', lang)}</h1>
      <p className="-mt-gap text-center text-body text-muted-foreground">{t('generating.subtitle', lang)}</p>
      <ImageGeneration
        status={done ? 'complete' : elapsed < 2 ? 'generating' : 'refining'}
        statusText={t('generating.title', lang)}
        showStatus={false}
        className="w-[720px]"
        mediaClassName="grayscale"
      >
        {photoUrl ? <img src={photoUrl} alt="" /> : null}
      </ImageGeneration>

      <div className="flex w-[720px] flex-col gap-gap-sm" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
        <div className="flex items-baseline justify-between">
          <span className="text-body font-medium">{t(step.key, lang)}</span>
          <span className="text-lead font-semibold tabular-nums">{pct}%</span>
        </div>
        <div className="h-5 overflow-hidden rounded-full bg-muted">
          <motion.div
            className="h-full rounded-full bg-accent"
            animate={{ width: `${pct}%` }}
            transition={{ duration: done ? 0.35 : 0.25, ease: 'easeOut' }}
          />
        </div>
      </div>
    </div>
  )
}
