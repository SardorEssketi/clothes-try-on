/**
 * The visitor's phone page, opened from the QR code: /r/<token>?l=<lang>.
 * Shows the result, lets them download or share it, says when it is deleted, and offers "Delete now".
 * No analytics, no third-party requests; the server sends no-store / noindex / no-referrer headers.
 */
import { Download, Share2, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'

import { LANGUAGES, LANGUAGE_NAMES, t, type Lang } from '@/i18n/strings'
import { cn } from '@/lib/utils'

type State = { kind: 'loading' } | { kind: 'ready'; expiresAt: Date } | { kind: 'expired' } | { kind: 'deleted' }

function initialLang(): Lang {
  const q = new URLSearchParams(location.search).get('l')
  if (q && (LANGUAGES as readonly string[]).includes(q)) return q as Lang
  for (const l of navigator.languages ?? []) {
    const base = l.slice(0, 2).toLowerCase()
    if ((LANGUAGES as readonly string[]).includes(base)) return base as Lang
  }
  return 'uz'
}

const token = location.pathname.split('/').filter(Boolean)[1] ?? ''
const imageUrl = `/r/${encodeURIComponent(token)}/image`

export function DownloadPage() {
  const [lang, setLang] = useState<Lang>(initialLang)
  const [state, setState] = useState<State>({ kind: 'loading' })
  const [confirming, setConfirming] = useState(false)
  const [canShare, setCanShare] = useState(false)

  useEffect(() => {
    document.documentElement.lang = lang
    document.title = t('download.title', lang)
  }, [lang])

  useEffect(() => {
    fetch(`/api/results/${encodeURIComponent(token)}`, { cache: 'no-store' })
      .then(async (r) => {
        if (!r.ok) return setState({ kind: 'expired' })
        const body = (await r.json()) as { expires_at: string }
        setState({ kind: 'ready', expiresAt: new Date(body.expires_at) })
      })
      .catch(() => setState({ kind: 'expired' }))
  }, [])

  useEffect(() => {
    const probe = new File([new Uint8Array(1)], 'try-on.jpg', { type: 'image/jpeg' })
    setCanShare(typeof navigator.canShare === 'function' && navigator.canShare({ files: [probe] }))
  }, [])

  // The page stays open on the phone: switch to "expired" when the time is up.
  useEffect(() => {
    if (state.kind !== 'ready') return
    const ms = state.expiresAt.getTime() - Date.now()
    const id = setTimeout(() => setState({ kind: 'expired' }), Math.max(0, Math.min(ms, 2 ** 31 - 1)))
    return () => clearTimeout(id)
  }, [state])

  const until = useMemo(() => {
    if (state.kind !== 'ready') return ''
    const locale = lang === 'uz' ? 'uz-UZ' : lang === 'ru' ? 'ru-RU' : 'en-GB'
    return new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' }).format(state.expiresAt)
  }, [state, lang])

  async function share() {
    try {
      const blob = await (await fetch(imageUrl, { cache: 'no-store' })).blob()
      const file = new File([blob], 'try-on.jpg', { type: blob.type || 'image/jpeg' })
      await navigator.share({ files: [file], title: t('download.title', lang) })
    } catch {
      /* cancelled by the visitor, or not supported: nothing to do */
    }
  }

  async function deleteNow() {
    if (!confirming) {
      setConfirming(true)
      setTimeout(() => setConfirming(false), 4000)
      return
    }
    await fetch(`/api/results/${encodeURIComponent(token)}`, { method: 'DELETE' }).catch(() => undefined)
    setState({ kind: 'deleted' })
  }

  return (
    <main className="mx-auto flex min-h-full max-w-md flex-col gap-5 px-5 pb-10 pt-5">
      <header className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium text-muted-foreground">{t('attract.tagline', lang)}</span>
        <nav className="flex rounded-full bg-secondary p-1" aria-label="Language">
          {LANGUAGES.map((l) => (
            <button
              key={l}
              type="button"
              aria-pressed={l === lang}
              onClick={() => setLang(l)}
              className={cn(
                'min-h-11 rounded-full px-3 text-sm font-medium',
                l === lang ? 'bg-foreground text-background' : 'text-muted-foreground',
              )}
            >
              {LANGUAGE_NAMES[l]}
            </button>
          ))}
        </nav>
      </header>

      {state.kind === 'loading' && <p className="py-20 text-center text-muted-foreground">{t('download.loading', lang)}</p>}

      {(state.kind === 'expired' || state.kind === 'deleted') && (
        <section className="flex flex-col items-center gap-3 py-16 text-center">
          <h1 className="text-2xl font-semibold">
            {state.kind === 'deleted' ? t('download.deleted', lang) : t('download.expiredTitle', lang)}
          </h1>
          {state.kind === 'expired' && <p className="text-base text-muted-foreground">{t('download.expiredBody', lang)}</p>}
        </section>
      )}

      {state.kind === 'ready' && (
        <>
          <h1 className="text-3xl font-semibold">{t('download.title', lang)}</h1>
          <img
            src={imageUrl}
            alt={t('download.title', lang)}
            className="w-full rounded-3xl bg-card shadow-sm"
            onError={() => setState({ kind: 'expired' })}
          />

          <div className="flex flex-col gap-3">
            <a
              href={`${imageUrl}?download=1`}
              download
              className="flex min-h-14 items-center justify-center gap-2 rounded-full bg-accent text-lg font-semibold text-accent-foreground active:scale-[0.98]"
            >
              <Download className="size-5" />
              {t('download.save', lang)}
            </a>
            {canShare && (
              <button
                type="button"
                onClick={share}
                className="flex min-h-14 items-center justify-center gap-2 rounded-full bg-secondary text-lg font-medium active:scale-[0.98]"
              >
                <Share2 className="size-5" />
                {t('download.share', lang)}
              </button>
            )}
          </div>

          <section className="flex flex-col gap-3 rounded-2xl bg-card p-4 text-sm shadow-sm">
            <p className="font-medium">{t('download.until', lang, { time: until })}</p>
            <p className="text-muted-foreground">{t('download.privacy', lang)}</p>
            <button
              type="button"
              onClick={deleteNow}
              className={cn(
                'flex min-h-12 items-center justify-center gap-2 rounded-full border text-sm font-medium',
                confirming ? 'border-destructive bg-destructive text-white' : 'border-border text-foreground',
              )}
            >
              <Trash2 className="size-4" />
              {confirming ? t('download.deleteConfirm', lang) : t('download.delete', lang)}
            </button>
          </section>
        </>
      )}
    </main>
  )
}
