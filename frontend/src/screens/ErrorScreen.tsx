import { TopBar } from '@/components/TopBar'
import { ImageGeneration } from '@/components/ui/image-generation'
import { t, type Lang } from '@/i18n/strings'

export function ErrorScreen({
  lang,
  onLang,
  limitReached,
  onRetry,
  onBack,
}: {
  lang: Lang
  onLang: (l: Lang) => void
  limitReached: boolean
  onRetry: () => void
  onBack: () => void
}) {
  return (
    <div className="flex h-full flex-col">
      <TopBar lang={lang} onLang={onLang} onBack={onBack} />
      <div className="flex flex-1 flex-col items-center justify-center gap-gap-lg px-gap-xl text-center">
        <h1 className="text-title font-semibold">{t('error.title', lang)}</h1>
        <p className="text-lead text-muted-foreground">{t(limitReached ? 'error.busy' : 'error.body', lang)}</p>
        <ImageGeneration
          status="error"
          statusText={t('error.title', lang)}
          showStatus={false}
          onRetry={limitReached ? undefined : onRetry}
          retryText={t('error.retry', lang)}
          className="w-[520px]"
        />
      </div>
    </div>
  )
}
