/**
 * Drag to reorder, with full keyboard support (Space grabs, arrows move, Space drops, Escape
 * cancels) and screen-reader announcements. From 21st.dev "Reorder List" (interior.dev,
 * https://21st.dev/@ddoemonn/components/reorder-list), restyled to the kiosk's tokens; a drag is
 * started from the grip only, so the controls inside a row stay usable on touch screens.
 */
import { useCallback, useId, useRef, useState } from 'react'
import { Reorder, useDragControls, useReducedMotion } from 'motion/react'

import { cn } from '@/lib/utils'

const CELL = { type: 'spring', stiffness: 520, damping: 34, mass: 0.45 } as const
const INSTANT = { duration: 0 } as const

const moveItem = <T,>(list: readonly T[], from: number, to: number): T[] => {
  const next = [...list]
  const [taken] = next.splice(from, 1)
  next.splice(to, 0, taken)
  return next
}

type Options<T> = {
  items: readonly T[]
  getId: (item: T) => string
  getLabel: (item: T) => string
  onReorder: (next: T[]) => void
  /** Called once a drag or a keyboard move settles: save the order here. */
  onCommit?: (next: T[]) => void
}

export function ReorderList<T>({ items, getId, getLabel, onReorder, onCommit, label, children }: Options<T> & {
  label: string
  children: (item: T) => React.ReactNode
}) {
  const [grabbed, setGrabbed] = useState<string | null>(null)
  const [spoken, setSpoken] = useState('')
  const live = useRef(items)
  live.current = items
  const snapshot = useRef<readonly T[] | null>(null)
  const reduced = useReducedMotion() === true
  const hintId = useId()

  const indexOf = useCallback((id: string) => live.current.findIndex((x) => getId(x) === id), [getId])

  const settle = useCallback(
    (id: string) => {
      snapshot.current = null
      const at = indexOf(id)
      setSpoken(`${getLabel(live.current[at])} dropped at position ${at + 1}.`)
      onCommit?.([...live.current])
    },
    [getLabel, indexOf, onCommit],
  )

  const keyDown = (id: string) => (e: React.KeyboardEvent<HTMLElement>) => {
    if (e.target !== e.currentTarget) return
    const held = grabbed === id
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault()
      if (held) {
        setGrabbed(null)
        settle(id)
      } else {
        snapshot.current = live.current
        setGrabbed(id)
        const at = indexOf(id)
        setSpoken(`${getLabel(live.current[at])} grabbed, position ${at + 1} of ${live.current.length}.`)
      }
    } else if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && held) {
      e.preventDefault()
      const from = indexOf(id)
      const to = from + (e.key === 'ArrowUp' ? -1 : 1)
      if (to < 0 || to >= live.current.length) return
      const next = moveItem(live.current, from, to)
      onReorder(next)
      setSpoken(`${getLabel(next[to])}, position ${to + 1} of ${next.length}.`)
    } else if (e.key === 'Escape' && held) {
      e.preventDefault()
      if (snapshot.current) onReorder([...snapshot.current])
      snapshot.current = null
      setGrabbed(null)
      setSpoken('Reorder cancelled, original order restored.')
    }
  }

  return (
    <div className="w-full">
      <Reorder.Group axis="y" values={items as T[]} onReorder={onReorder} aria-label={label} className="m-0 flex list-none flex-col gap-2 p-0">
        {items.map((item) => (
          <Row
            key={getId(item)}
            item={item}
            held={grabbed === getId(item)}
            reduced={reduced}
            hintId={hintId}
            label={getLabel(item)}
            onKeyDown={keyDown(getId(item))}
            onDragStart={() => (snapshot.current = live.current)}
            onDragEnd={() => settle(getId(item))}
            onBlur={() => {
              if (grabbed === getId(item)) {
                if (snapshot.current) onReorder([...snapshot.current])
                setGrabbed(null)
              }
            }}
          >
            {children(item)}
          </Row>
        ))}
      </Reorder.Group>
      <span id={hintId} className="sr-only">
        Drag the grip to reorder. With the keyboard, Space grabs the row, the arrow keys move it, Space drops it, and Escape puts
        everything back.
      </span>
      <span role="status" aria-live="polite" className="sr-only">
        {spoken}
      </span>
    </div>
  )
}

function Row<T>({ item, held, reduced, hintId, label, children, onKeyDown, onDragStart, onDragEnd, onBlur }: {
  item: T
  held: boolean
  reduced: boolean
  hintId: string
  label: string
  children: React.ReactNode
  onKeyDown: (e: React.KeyboardEvent<HTMLElement>) => void
  onDragStart: () => void
  onDragEnd: () => void
  onBlur: () => void
}) {
  const controls = useDragControls()
  const [dragging, setDragging] = useState(false)
  const lifted = held || dragging
  return (
    <Reorder.Item
      value={item}
      dragListener={false}
      dragControls={controls}
      tabIndex={0}
      role="button"
      aria-describedby={hintId}
      aria-pressed={held}
      aria-label={label}
      onKeyDown={onKeyDown}
      onDragStart={() => {
        setDragging(true)
        onDragStart()
      }}
      onDragEnd={() => {
        setDragging(false)
        onDragEnd()
      }}
      onBlur={onBlur}
      transition={reduced ? INSTANT : CELL}
      whileDrag={reduced ? undefined : { scale: 1.02 }}
      className={cn(
        'relative flex items-center gap-3 rounded-2xl border bg-card px-3 py-2.5 outline-none transition-[border-color,box-shadow] focus-visible:ring-3 focus-visible:ring-ring/40',
        lifted ? 'z-10 border-accent shadow-lg' : 'border-border',
        held && 'bg-accent/5',
      )}
    >
      <button
        type="button"
        aria-hidden
        tabIndex={-1}
        onPointerDown={(e) => controls.start(e)}
        style={{ touchAction: 'none' }}
        className={cn('grid h-12 w-8 shrink-0 cursor-grab place-items-center rounded-lg active:cursor-grabbing', lifted ? 'text-foreground' : 'text-muted-foreground/60')}
      >
        <svg width="10" height="14" viewBox="0 0 10 14" fill="currentColor">
          <circle cx="2.5" cy="2.5" r="1.2" />
          <circle cx="7.5" cy="2.5" r="1.2" />
          <circle cx="2.5" cy="7" r="1.2" />
          <circle cx="7.5" cy="7" r="1.2" />
          <circle cx="2.5" cy="11.5" r="1.2" />
          <circle cx="7.5" cy="11.5" r="1.2" />
        </svg>
      </button>
      <div className="min-w-0 flex-1">{children}</div>
    </Reorder.Item>
  )
}
