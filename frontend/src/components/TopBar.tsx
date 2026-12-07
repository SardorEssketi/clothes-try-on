import { ArrowLeft } from 'lucide-react'

import { SegmentedControl } from '@/components/ui/segmented-control'
import { LANGUAGE_NAMES, LANGUAGES, t, type Lang } from '@/i18n/strings'

/** Back button (optional) on the left, language switch on the right. Shown on every screen. */
export function TopBar({ lang, onLang, onBack }: { lang: Lang; onLang: (l: Lang) => void; onBack?: () => void }) {
  return (
    <header className="flex h-touch-lg shrink-0 items-center justify-between px-gap-lg pt-gap">
      {onBack ? (
        <button
          type="button"
          onClick={onBack}
          className="flex h-touch items-center gap-gap-sm rounded-full bg-secondary pl-gap-sm pr-gap text-caption font-medium transition-transform active:scale-95"
        >
          <ArrowLeft className="size-8" />
          {t('common.back', lang)}
        </button>
      ) : (
        <span />
      )}
      <SegmentedControl
        aria-label="Language"
        value={lang}
        onValueChange={onLang}
        options={LANGUAGES.map((l) => ({ value: l, label: LANGUAGE_NAMES[l] }))}
      />
    </header>
  )
}
