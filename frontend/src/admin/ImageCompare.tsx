/**
 * Before / after slider for the photo cleaning.
 * Adapted from 21st.dev "Image Compare" (chatcn, https://21st.dev/@aadixc0de/components/image-compare):
 * same behaviour (drag the handle, click anywhere, arrow keys; a label on each side), restyled to the
 * kiosk's tokens and cut down to what the admin needs.
 */
import * as React from 'react'

import { cn } from '@/lib/utils'

export function ImageCompare({ before, after, beforeLabel = 'Before', afterLabel = 'After', className }: {
  before: string
  after: string
  beforeLabel?: string
  afterLabel?: string
  className?: string
}) {
  const [pos, setPos] = React.useState(50)
  const ref = React.useRef<HTMLDivElement>(null)
  const dragging = React.useRef(false)

  const at = (clientX: number) => {
    const r = ref.current!.getBoundingClientRect()
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)))
  }

  return (
    <div
      ref={ref}
      className={cn('relative aspect-square w-full touch-pan-y overflow-hidden rounded-2xl border border-border bg-white select-none', className)}
      onPointerDown={(e) => {
        dragging.current = true
        ;(e.target as HTMLElement).setPointerCapture?.(e.pointerId)
        at(e.clientX)
      }}
      onPointerMove={(e) => dragging.current && at(e.clientX)}
      onPointerUp={() => (dragging.current = false)}
      onPointerCancel={() => (dragging.current = false)}
    >
      <img src={after} alt={afterLabel} className="absolute inset-0 size-full object-contain" draggable={false} />
      <img
        src={before}
        alt={beforeLabel}
        className="absolute inset-0 size-full object-contain"
        style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}
        draggable={false}
      />
      <div className="pointer-events-none absolute inset-y-0 w-0.5 bg-foreground/80" style={{ left: `${pos}%` }}>
        <div className="absolute top-1/2 left-1/2 grid size-9 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-card text-foreground shadow-md">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
            <path d="m9 6-6 6 6 6M15 6l6 6-6 6" />
          </svg>
        </div>
      </div>
      <span className={cn('absolute top-3 left-3 rounded-full bg-foreground/75 px-2.5 py-1 text-xs font-medium text-background transition-opacity', pos < 18 && 'opacity-0')}>
        {beforeLabel}
      </span>
      <span className={cn('absolute top-3 right-3 rounded-full bg-foreground/75 px-2.5 py-1 text-xs font-medium text-background transition-opacity', pos > 82 && 'opacity-0')}>
        {afterLabel}
      </span>
      <input
        type="range"
        min={0}
        max={100}
        value={Math.round(pos)}
        onChange={(e) => setPos(Number(e.target.value))}
        aria-label={`${beforeLabel} / ${afterLabel}`}
        className="absolute inset-x-0 bottom-0 h-0 opacity-0 focus:h-auto"
      />
    </div>
  )
}
