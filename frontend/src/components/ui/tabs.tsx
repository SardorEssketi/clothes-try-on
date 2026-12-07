/**
 * Animated Tabs - from 21st.dev: kuratlielia/tabs
 * https://21st.dev/kuratlielia/tabs
 * Kiosk adaptation: radix-ui package import, 64px scroll arrows (see tabs-utils/tabs.module.css).
 * Touch: the row is dragged with a finger (or mouse) with momentum; a tab is selected only by a tap,
 * never by the start of a drag (Radix selects on mousedown, which made swiping switch tabs).
 * The panel height-morph is kept; the catalog panel has a fixed height so it does not jump.
 */
import { Tabs as TabsPrimitive } from 'radix-ui'
import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { ComponentPropsWithoutRef, RefObject } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { AnimatePresence, LayoutGroup, animate, motion, useReducedMotion } from 'motion/react'
import type { AnimationPlaybackControls, Variants } from 'motion/react'

import { motionTokens } from '@/components/ui/tabs-utils/motion-tokens'
import styles from '@/components/ui/tabs-utils/tabs.module.css'

type RootProps = ComponentPropsWithoutRef<typeof TabsPrimitive.Root>

const TabsContext = createContext<{
  active: string
  layoutId: string
  direction: number
  panelHeightRef: RefObject<number | null>
  leavingRectRef: RefObject<DOMRect | null>
  select: (value: string) => void
}>({
  active: '',
  layoutId: 'tabs',
  direction: 1,
  panelHeightRef: { current: null },
  leavingRectRef: { current: null },
  select: () => undefined,
})

export function Tabs({ value, defaultValue, onValueChange, className, ...props }: RootProps) {
  const [internal, setInternal] = useState(defaultValue ?? '')
  const [direction, setDirection] = useState(1)
  const active = value ?? internal
  const layoutId = useId()
  const root = useRef<HTMLDivElement>(null)
  const panelHeightRef = useRef<number | null>(null)
  const leavingRectRef = useRef<DOMRect | null>(null)

  function handleChange(next: string) {
    const frame = root.current
    leavingRectRef.current =
      frame?.querySelector(':scope > [role="tabpanel"][data-state="active"]')?.getBoundingClientRect() ?? null
    const order = frame
      ? Array.from(frame.querySelectorAll<HTMLElement>('[role="tab"][data-value]'))
          .filter((tab) => tab.closest(`.${styles.root}`) === frame)
          .map((tab) => tab.dataset.value)
      : []
    const from = order.indexOf(active)
    const to = order.indexOf(next)
    if (from >= 0 && to >= 0 && from !== to) setDirection(to > from ? 1 : -1)
    if (value === undefined) setInternal(next)
    onValueChange?.(next)
  }

  return (
    <TabsContext.Provider value={{ active, layoutId, direction, panelHeightRef, leavingRectRef, select: handleChange }}>
      <LayoutGroup id={layoutId}>
        <TabsPrimitive.Root
          {...props}
          ref={root}
          className={[styles.root, className].filter(Boolean).join(' ')}
          value={active}
          onValueChange={handleChange}
        />
      </LayoutGroup>
    </TabsContext.Provider>
  )
}

export function TabsList({ className, ...props }: ComponentPropsWithoutRef<typeof TabsPrimitive.List>) {
  const { active } = useContext(TabsContext)
  const reduced = useReducedMotion()
  const shell = useRef<HTMLDivElement>(null)
  const viewport = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [edges, setEdges] = useState({ overflow: false, left: false, right: false })

  const update = useCallback(() => {
    const frame = shell.current
    const scroll = viewport.current
    if (!frame || !scroll) return
    const max = Math.max(0, scroll.scrollWidth - scroll.clientWidth)
    const next = {
      overflow: scroll.scrollWidth > frame.clientWidth + 1,
      left: scroll.scrollLeft > 8,
      right: scroll.scrollLeft < max - 8,
    }
    setEdges((p) => (p.overflow === next.overflow && p.left === next.left && p.right === next.right ? p : next))
  }, [])

  const reveal = useCallback(
    (tab: HTMLElement | null) => {
      const scroll = viewport.current
      if (!scroll || !tab) return
      // Kiosk: the first tab scrolls fully left, so the arrow never covers it.
      if (tab === tab.parentElement?.firstElementChild) {
        scroll.scrollTo({ left: 0, behavior: reduced ? 'instant' : 'smooth' })
        return
      }
      const frame = scroll.getBoundingClientRect()
      const item = tab.getBoundingClientRect()
      const max = Math.max(0, scroll.scrollWidth - scroll.clientWidth)
      const left = frame.left + (scroll.scrollLeft > 1 ? 72 : 0)
      const right = frame.right - (scroll.scrollLeft < max - 1 ? 72 : 0)
      const delta = item.left < left ? item.left - left : item.right > right ? item.right - right : 0
      if (delta) scroll.scrollBy({ left: delta, behavior: reduced ? 'instant' : 'smooth' })
    },
    [reduced],
  )

  useLayoutEffect(() => {
    const frame = shell.current
    const scroll = viewport.current
    const content = list.current
    if (!frame || !scroll || !content) return
    const observer = new ResizeObserver(update)
    observer.observe(frame)
    observer.observe(scroll)
    observer.observe(content)
    scroll.addEventListener('scroll', update, { passive: true })
    update()
    return () => {
      observer.disconnect()
      scroll.removeEventListener('scroll', update)
    }
  }, [update])

  useLayoutEffect(() => {
    reveal(list.current?.querySelector<HTMLElement>('[role="tab"][data-state="active"]') ?? null)
  }, [active, reveal])

  // Drag to scroll (finger or mouse) with momentum. A drag never selects a tab.
  const drag = useRef({ active: false, id: -1, startX: 0, startLeft: 0, moved: false, lastX: 0, lastT: 0, v: 0 })
  const glide = useRef(0)
  const DRAG_THRESHOLD = 10

  function onPointerDown(e: React.PointerEvent) {
    if (e.button !== 0 || !viewport.current) return
    cancelAnimationFrame(glide.current)
    drag.current = { active: true, id: e.pointerId, startX: e.clientX, startLeft: viewport.current.scrollLeft, moved: false, lastX: e.clientX, lastT: e.timeStamp, v: 0 }
  }
  function onPointerMove(e: React.PointerEvent) {
    const d = drag.current
    const scroll = viewport.current
    if (!d.active || d.id !== e.pointerId || !scroll) return
    const dx = e.clientX - d.startX
    if (!d.moved && Math.abs(dx) > DRAG_THRESHOLD) {
      d.moved = true
      scroll.setPointerCapture(e.pointerId)
    }
    if (!d.moved) return
    scroll.scrollLeft = d.startLeft - dx
    const dt = e.timeStamp - d.lastT
    if (dt > 0) d.v = 0.8 * ((e.clientX - d.lastX) / dt) + 0.2 * d.v // px per ms, smoothed
    d.lastX = e.clientX
    d.lastT = e.timeStamp
  }
  function onPointerEnd(e: React.PointerEvent) {
    const d = drag.current
    const scroll = viewport.current
    if (!d.active || d.id !== e.pointerId) return
    d.active = false
    if (!d.moved || !scroll) return
    // Momentum: keep gliding and slow down.
    let v = -d.v * 16 // px per frame
    if (reduced || Math.abs(v) < 1) return
    const step = () => {
      v *= 0.93
      scroll.scrollLeft += v
      if (Math.abs(v) > 0.5) glide.current = requestAnimationFrame(step)
    }
    glide.current = requestAnimationFrame(step)
  }
  useEffect(() => () => cancelAnimationFrame(glide.current), [])

  const scrollTabs = (dir: number) =>
    viewport.current?.scrollBy({
      left: dir * (viewport.current?.clientWidth ?? 0) * 0.75,
      behavior: reduced ? 'instant' : 'smooth',
    })

  return (
    <div ref={shell} className={styles.listShell} data-overflow={edges.overflow} data-left={edges.left} data-right={edges.right}>
      {edges.overflow && (
        <button
          type="button"
          className={`${styles.scrollButton} ${styles.scrollLeft}`}
          aria-label="Scroll tabs left"
          disabled={!edges.left}
          onClick={() => scrollTabs(-1)}
        >
          <ChevronLeft width={32} height={32} aria-hidden="true" />
        </button>
      )}
      <motion.div
        ref={viewport}
        layoutScroll
        className={styles.viewport}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
        onClickCapture={(event) => {
          // The click that ends a drag must not select the tab under the finger.
          if (drag.current.moved) {
            event.stopPropagation()
            event.preventDefault()
            drag.current.moved = false
          }
        }}
        onWheel={(event) => {
          // Mouse wheel on a laptop: vertical wheel scrolls the row sideways.
          const scroll = viewport.current
          if (scroll && Math.abs(event.deltaY) > Math.abs(event.deltaX)) scroll.scrollLeft += event.deltaY
        }}
        onFocusCapture={(event) => {
          if (event.target instanceof HTMLElement && event.target.getAttribute('role') === 'tab') reveal(event.target)
        }}
      >
        <TabsPrimitive.List {...props} ref={list} className={[styles.list, className].filter(Boolean).join(' ')} />
      </motion.div>
      {edges.overflow && (
        <button
          type="button"
          className={`${styles.scrollButton} ${styles.scrollRight}`}
          aria-label="Scroll tabs right"
          disabled={!edges.right}
          onClick={() => scrollTabs(1)}
        >
          <ChevronRight width={32} height={32} aria-hidden="true" />
        </button>
      )}
    </div>
  )
}

export function TabsTrigger({ className, children, value, ...props }: ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>) {
  const { active, select } = useContext(TabsContext)
  const reduced = useReducedMotion()
  return (
    <TabsPrimitive.Trigger
      {...props}
      value={value}
      data-value={value}
      className={[styles.trigger, className].filter(Boolean).join(' ')}
      // Radix selects on mousedown; stop that so starting a drag on a tab does not switch tabs.
      // The tap (click) selects instead; the row cancels the click when it was a drag.
      onMouseDown={(event) => event.preventDefault()}
      onClick={() => select(value)}
    >
      {active === value && (
        <motion.span
          className={styles.selection}
          layoutId="selection"
          layoutDependency={active}
          transition={reduced ? { duration: 0 } : motionTokens.spring.morph}
          aria-hidden="true"
        />
      )}
      <span className={styles.triggerLabel}>{children}</span>
    </TabsPrimitive.Trigger>
  )
}

const panelMotion: Variants = {
  enter: (direction: number) => ({ opacity: 0, x: direction * 8 }),
  center: {
    opacity: 1,
    x: 0,
    transition: {
      opacity: { duration: motionTokens.duration.standard, ease: [...motionTokens.ease.enter] },
      x: motionTokens.spring.smooth,
    },
  },
  exit: (direction: number) => ({
    opacity: 0,
    x: direction * -6,
    transition: { duration: motionTokens.duration.instant, ease: [...motionTokens.ease.standard] },
  }),
}

const panelFade: Variants = {
  enter: { opacity: 0, x: 0 },
  center: { opacity: 1, x: 0, transition: { duration: motionTokens.duration.instant } },
  exit: { opacity: 0, x: 0, transition: { duration: 0.1 } },
}

export function TabsContent({ className, value, forceMount, children, ...props }: ComponentPropsWithoutRef<typeof TabsPrimitive.Content>) {
  const { active, direction, panelHeightRef, leavingRectRef } = useContext(TabsContext)
  const reduced = useReducedMotion()
  const panel = useRef<HTMLDivElement>(null)
  const selected = active === value
  const classes = [styles.content, className].filter(Boolean).join(' ')

  useLayoutEffect(() => {
    const node = panel.current
    if (!node || forceMount) return
    if (!selected) {
      const before = leavingRectRef.current
      const now = node.getBoundingClientRect()
      if (before) node.style.translate = `${before.left - now.left}px ${before.top - now.top}px`
      node.inert = true
      return
    }
    node.style.translate = ''
    node.inert = false
    const from = panelHeightRef.current
    const to = node.offsetHeight
    let controls: AnimationPlaybackControls | undefined
    const release = () => {
      node.style.height = ''
      node.style.overflow = ''
    }
    if (from !== null && Math.abs(from - to) > 1 && !reduced) {
      if (to > from) node.style.overflow = 'clip'
      controls = animate(node, { height: [from, to] }, { ...motionTokens.spring.smooth, onComplete: release })
    }
    panelHeightRef.current = controls && from !== null ? from : to
    const observer = new ResizeObserver(() => {
      panelHeightRef.current = node.offsetHeight
    })
    observer.observe(node)
    return () => {
      observer.disconnect()
      controls?.stop()
      release()
    }
  }, [selected, reduced, forceMount, panelHeightRef, leavingRectRef])

  if (forceMount)
    return (
      <TabsPrimitive.Content {...props} value={value} forceMount className={classes}>
        {children}
      </TabsPrimitive.Content>
    )

  return (
    <AnimatePresence initial={false} mode="popLayout" custom={direction}>
      {selected && (
        <TabsPrimitive.Content {...props} key={value} value={value} forceMount asChild>
          <motion.div
            ref={panel}
            className={classes}
            custom={direction}
            variants={reduced ? panelFade : panelMotion}
            initial="enter"
            animate="center"
            exit="exit"
          >
            {children}
          </motion.div>
        </TabsPrimitive.Content>
      )}
    </AnimatePresence>
  )
}

export default Tabs
