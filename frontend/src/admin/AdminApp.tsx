/** Admin panel shell: sign-in, then Products and Ads pages (hash routes, works on laptop and phone). */
import * as React from 'react'
import { Loader2, LogOut, Shirt } from 'lucide-react'

import { cn } from '@/lib/utils'
import { type Meta, admin, setSignedOutHandler } from './api'
import { Login } from './Login'
import { ProductsPage } from './ProductsPage'

type Page = 'products' | 'ads'
const PAGES: { id: Page; label: string }[] = [
  { id: 'products', label: 'Products' },
  { id: 'ads', label: 'Ads' },
]
const AdsPage = React.lazy(() => import('./AdsPage').then((m) => ({ default: m.AdsPage })))

const pageFromHash = (): Page => (location.hash === '#/ads' ? 'ads' : 'products')

export function AdminApp() {
  const [state, setState] = React.useState<'checking' | 'out' | 'in'>('checking')
  const [meta, setMeta] = React.useState<Meta | null>(null)
  const [page, setPage] = React.useState<Page>(pageFromHash)

  const enter = React.useCallback(async () => {
    try {
      setMeta(await admin.meta())
      setState('in')
    } catch {
      setState('out')
    }
  }, [])

  React.useEffect(() => {
    setSignedOutHandler(() => setState('out'))
    void enter()
    const onHash = () => setPage(pageFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [enter])

  if (state === 'checking') {
    return (
      <div className="grid min-h-svh place-items-center text-muted-foreground">
        <Loader2 className="size-6 animate-spin" />
      </div>
    )
  }
  if (state === 'out' || !meta) return <Login onSignedIn={() => void enter()} />

  return (
    <div className="min-h-svh">
      <header className="sticky top-0 z-40 border-b border-border bg-background/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
          <div className="grid size-9 place-items-center rounded-xl bg-primary text-primary-foreground">
            <Shirt className="size-5" aria-hidden />
          </div>
          <nav className="flex gap-1" aria-label="Admin pages">
            {PAGES.map((p) => (
              <a
                key={p.id}
                href={`#/${p.id}`}
                aria-current={page === p.id ? 'page' : undefined}
                className={cn(
                  'rounded-xl px-3 py-2 text-sm font-medium transition-colors',
                  page === p.id ? 'bg-secondary text-foreground' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {p.label}
              </a>
            ))}
          </nav>
          <button
            type="button"
            onClick={async () => {
              await admin.logout().catch(() => {})
              setState('out')
            }}
            className="ml-auto inline-flex h-10 items-center gap-2 rounded-xl px-3 text-sm text-muted-foreground hover:bg-secondary hover:text-foreground"
          >
            <LogOut className="size-4" /> <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {page === 'products' ? (
          <ProductsPage meta={meta} />
        ) : (
          <React.Suspense fallback={<Loader2 className="mx-auto mt-20 size-6 animate-spin text-muted-foreground" />}>
            <AdsPage meta={meta} />
          </React.Suspense>
        )}
      </main>
    </div>
  )
}
