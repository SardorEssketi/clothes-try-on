/**
 * Small admin building blocks in the kiosk's style (ivory, ink, terracotta, large radius).
 * Field/Input/Label follow the shadcn "field" pattern used by the 21st.dev Login Card
 * (hirael/login-01, MIT); Modal is the radix Dialog the kiosk already uses, as a fixed overlay.
 */
import * as React from 'react'
import { Dialog as D } from 'radix-ui'
import { X } from 'lucide-react'

import { cn } from '@/lib/utils'

export function Label({ className, ...p }: React.ComponentProps<'label'>) {
  return <label className={cn('text-xs font-medium tracking-wide text-muted-foreground uppercase', className)} {...p} />
}

export function Field({ label, hint, htmlFor, children, className }: {
  label: string
  hint?: React.ReactNode
  htmlFor?: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex flex-col gap-1.5', className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  )
}

const control =
  'h-11 w-full rounded-xl border border-input bg-card px-3 text-base text-foreground outline-none transition-[border-color,box-shadow] placeholder:text-muted-foreground/70 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30 disabled:opacity-50 aria-invalid:border-destructive md:text-sm'

export function Input({ className, ...p }: React.ComponentProps<'input'>) {
  return <input className={cn(control, className)} {...p} />
}

export function Select({ className, ...p }: React.ComponentProps<'select'>) {
  return <select className={cn(control, 'pr-8', className)} {...p} />
}

/** On/off switch (role="switch"). */
export function Switch({ checked, onChange, label, disabled }: {
  checked: boolean
  onChange: (v: boolean) => void
  label: string
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        'relative inline-flex h-7 w-12 shrink-0 items-center rounded-full border-2 border-transparent transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40 disabled:opacity-50',
        checked ? 'bg-accent' : 'bg-input',
      )}
    >
      <span
        className={cn(
          'pointer-events-none block size-6 rounded-full bg-card shadow transition-transform',
          checked ? 'translate-x-5' : 'translate-x-0',
        )}
      />
    </button>
  )
}

/** Choice of a few options, one tap each. */
export function Segmented<T extends string>({ value, options, onChange, label }: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
  label: string
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex w-full rounded-xl bg-secondary p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            'h-9 flex-1 rounded-lg px-3 text-sm font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/40',
            value === o.value ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function ProgressBar({ value, label }: { value: number; label: string }) {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex justify-between text-xs text-muted-foreground">
        <span>{label}</span>
        <span className="tabular-nums">{Math.round(value)}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-secondary" role="progressbar" aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
        <div className="h-full rounded-full bg-accent transition-[width] duration-200" style={{ width: `${Math.max(2, value)}%` }} />
      </div>
    </div>
  )
}

export function Notice({ tone = 'info', children }: { tone?: 'info' | 'error'; children: React.ReactNode }) {
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn(
        'rounded-xl border px-3 py-2 text-sm',
        tone === 'error' ? 'border-destructive/40 bg-destructive/10 text-destructive' : 'border-border bg-secondary text-foreground',
      )}
    >
      {children}
    </div>
  )
}

/** Full-screen on a phone, a centred panel on a laptop. */
export function Modal({ open, onOpenChange, title, children, wide, footer }: {
  open: boolean
  onOpenChange: (v: boolean) => void
  title: string
  children: React.ReactNode
  footer?: React.ReactNode
  wide?: boolean
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-foreground/50 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <D.Content
          aria-describedby={undefined}
          className={cn(
            'fixed inset-0 z-50 flex flex-col bg-background outline-none data-[state=open]:animate-in data-[state=open]:fade-in-0 sm:inset-auto sm:top-1/2 sm:left-1/2 sm:max-h-[92svh] sm:w-[calc(100vw-2rem)] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-3xl sm:border sm:border-border sm:shadow-2xl',
            wide ? 'sm:max-w-4xl' : 'sm:max-w-md',
          )}
        >
          <div className="flex items-center justify-between gap-4 border-b border-border px-5 py-4">
            <D.Title className="text-lg font-semibold tracking-tight">{title}</D.Title>
            <D.Close className="grid size-10 place-items-center rounded-full text-muted-foreground hover:bg-secondary hover:text-foreground" aria-label="Close">
              <X className="size-5" />
            </D.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">{children}</div>
          {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-border px-5 py-4">{footer}</div>}
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}

/** "Are you sure?" before anything that cannot be undone. */
export function Confirm({ open, onOpenChange, title, body, confirmLabel, onConfirm, busy }: {
  open: boolean
  onOpenChange: (v: boolean) => void
  title: string
  body: React.ReactNode
  confirmLabel: string
  onConfirm: () => void
  busy?: boolean
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-foreground/50" />
        <D.Content
          role="alertdialog"
          aria-describedby={undefined}
          className="fixed top-1/2 left-1/2 z-50 w-[calc(100vw-2rem)] max-w-sm -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-background p-6 shadow-2xl outline-none"
        >
          <D.Title className="text-lg font-semibold">{title}</D.Title>
          <div className="mt-2 text-sm text-muted-foreground">{body}</div>
          <div className="mt-6 flex justify-end gap-2">
            <D.Close className="h-10 rounded-xl px-4 text-sm font-medium hover:bg-secondary">Cancel</D.Close>
            <button
              type="button"
              disabled={busy}
              onClick={onConfirm}
              className="h-10 rounded-xl bg-destructive px-4 text-sm font-medium text-white hover:bg-destructive/90 disabled:opacity-50"
            >
              {confirmLabel}
            </button>
          </div>
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}
