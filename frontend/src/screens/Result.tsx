import { Shirt } from 'lucide-react'

import { TopBar } from '@/components/TopBar'
import { ImageGeneration } from '@/components/ui/image-generation'
import { QRCode } from '@/components/ui/qr-code'
import { t, type Lang } from '@/i18n/strings'
import type { GenerateResult } from '@/lib/api'

export function Result({
  lang,
  onLang,
  result,
  onAnother,
  onFinish,
}: {
  lang: Lang
  onLang: (l: Lang) => void
  result: GenerateResult
  onAnother: () => void
  onFinish: () => void
}) {
  return (
    <div className="flex h-full flex-col">
      <TopBar lang={lang} onLang={onLang} />
      <h1 className="px-gap-lg pt-gap text-title font-semibold">{t('result.title', lang)}</h1>

      <div className="mt-gap flex justify-center px-gap-lg">
        <ImageGeneration status="complete" showStatus={false} className="w-[780px]" label={t('result.title', lang)}>
          <img src={result.image_url} alt={t('result.title', lang)} />
        </ImageGeneration>
      </div>

      <div className="mx-gap-lg mt-gap flex items-center gap-gap-lg rounded-3xl bg-card p-gap shadow-sm">
        <QRCode value={`${result.url}?l=${lang}`} size={220} variant="rounded" reveal="load" color="#1f1b17" background="#fdfbf7" className="shrink-0 rounded-xl" />
        <div className="flex flex-col gap-gap-sm">
          <p className="text-body">{t('result.qr', lang)}</p>
          <p className="text-caption text-muted-foreground">{t('result.expires', lang)}</p>
        </div>
      </div>

      <div className="mt-auto flex gap-gap px-gap-lg pb-gap-lg">
        <button
          type="button"
          onClick={onAnother}
          className="flex h-touch-lg flex-[3] items-center justify-center gap-gap-sm rounded-full bg-accent text-lead font-semibold text-accent-foreground active:scale-[0.98]"
        >
          <Shirt className="size-9" />
          {t('result.another', lang)}
        </button>
        <button
          type="button"
          onClick={onFinish}
          className="h-touch-lg flex-[2] rounded-full bg-secondary text-lead font-medium active:scale-[0.98]"
        >
          {t('result.finish', lang)}
        </button>
      </div>
    </div>
  )
}
