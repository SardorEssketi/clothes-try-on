/**
 * Admin sign-in: one password. Structure from 21st.dev "Login Card" (hirael/login-01, MIT,
 * https://21st.dev/@mohammadshehadeh/components/login-01): centred card, header, password field
 * with show/hide, error line, submit with a pending state; no e-mail or social sign-in here.
 */
import * as React from 'react'
import { ArrowRight, CircleAlert, Eye, EyeOff, Loader2, Shirt } from 'lucide-react'

import { ApiError, admin } from './api'

export function Login({ onSignedIn }: { onSignedIn: () => void }) {
  const [password, setPassword] = React.useState('')
  const [show, setShow] = React.useState(false)
  const [pending, setPending] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!password) return setError('Enter the password.')
    setPending(true)
    setError(null)
    try {
      await admin.login(password)
      setPassword('')
      onSignedIn()
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        const s = (err.detail as { retry_after_s?: number })?.retry_after_s ?? 900
        setError(`Too many wrong passwords. Try again in ${Math.ceil(s / 60)} min.`)
      } else if (err instanceof ApiError && err.status === 401) setError('Wrong password.')
      else if (err instanceof ApiError && err.status === 503) setError('The admin password is not set up on the server yet.')
      else if (err instanceof ApiError && err.status === 404) setError('The admin panel works on the hosted version only, not on the kiosk PC.')
      else setError('Could not sign in. Check the connection and try again.')
    } finally {
      setPending(false)
    }
  }

  return (
    <main className="flex min-h-svh items-center justify-center px-5 py-16">
      <div className="w-full max-w-sm">
        <div className="rounded-3xl border border-border bg-card shadow-[8px_8px_0_0_var(--border)]">
          <div className="flex flex-col items-center gap-3 border-b border-border px-8 pt-8 pb-6 text-center">
            <div className="grid size-12 place-items-center rounded-2xl bg-primary text-primary-foreground">
              <Shirt className="size-6" aria-hidden />
            </div>
            <h1 className="text-2xl font-semibold tracking-tight">Try-on admin</h1>
            <p className="text-sm text-muted-foreground">Products and ads for the store screens.</p>
          </div>
          <form noValidate onSubmit={submit} className="flex flex-col gap-4 p-8">
            {error && (
              <div role="alert" className="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                <CircleAlert className="size-4 shrink-0" aria-hidden />
                {error}
              </div>
            )}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="admin-password" className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                Password
              </label>
              <div className="flex h-11 items-center rounded-xl border border-input bg-background focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30">
                <input
                  id="admin-password"
                  type={show ? 'text' : 'password'}
                  autoComplete="current-password"
                  autoFocus
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="h-full min-w-0 flex-1 bg-transparent px-3 text-base outline-none md:text-sm"
                />
                <button
                  type="button"
                  onClick={() => setShow((v) => !v)}
                  aria-label={show ? 'Hide password' : 'Show password'}
                  aria-pressed={show}
                  className="mr-1 grid size-9 place-items-center rounded-lg text-muted-foreground hover:bg-secondary"
                >
                  {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </div>
            <button
              type="submit"
              disabled={pending}
              className="group inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-primary text-sm font-medium text-primary-foreground hover:bg-primary/85 disabled:opacity-60"
            >
              {pending ? (
                <>
                  <Loader2 className="size-4 animate-spin" /> Signing in…
                </>
              ) : (
                <>
                  Sign in <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
                </>
              )}
            </button>
          </form>
        </div>
        <p className="mt-4 text-center text-xs text-muted-foreground">5 wrong tries lock this device out for 15 minutes.</p>
      </div>
    </main>
  )
}
