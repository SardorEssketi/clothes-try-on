/**
 * Image Generation - from 21st.dev: starc007/image-generation (beui.dev)
 * https://21st.dev/starc007/image-generation
 * Kiosk adaptation: status line in body-size type, larger dither dots for a big screen,
 * no resolution badge by default, 64px+ retry button. Status text comes from the caller (i18n).
 */
import { Check, CircleAlert, RotateCcw } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import type { CSSProperties, ReactNode } from 'react'
import { useEffect, useRef } from 'react'

import { EASE_IN_OUT, EASE_OUT, SPRING_PRESS } from '@/components/ui/image-generation-utils/ease'
import { useHoverCapable } from '@/components/ui/image-generation-utils/use-hover-capable'
import { cn } from '@/lib/utils'

export type ImageGenerationStatus = 'queued' | 'generating' | 'refining' | 'complete' | 'error'

export interface ImageGenerationProps {
  children?: ReactNode
  status?: ImageGenerationStatus
  label?: string
  resolution?: string
  aspectRatio?: CSSProperties['aspectRatio']
  interactive?: boolean
  statusText?: string
  showStatus?: boolean
  onRetry?: () => void
  retryText?: string
  className?: string
  mediaClassName?: string
  statusClassName?: string
}

const MEDIA_STATE: Record<ImageGenerationStatus, { filter: string; opacity: number; scale: number }> = {
  queued: { filter: 'blur(4px) saturate(0.75)', opacity: 0, scale: 1.02 },
  generating: { filter: 'blur(3px) saturate(0.85)', opacity: 0, scale: 1.015 },
  refining: { filter: 'blur(1.5px) saturate(0.95)', opacity: 0.62, scale: 1.005 },
  complete: { filter: 'blur(0px) saturate(1)', opacity: 1, scale: 1 },
  error: { filter: 'blur(2px) saturate(0.5)', opacity: 0.28, scale: 1 },
}

const OVERLAY_OPACITY: Record<ImageGenerationStatus, number> = {
  queued: 1,
  generating: 1,
  refining: 0.48,
  complete: 0,
  error: 0,
}

const DOT_GAP = 22
const TWO_PI = Math.PI * 2

function DitherMark({ status, reduce }: { status: ImageGenerationStatus; reduce: boolean }) {
  if (status === 'complete') return <Check aria-hidden="true" className="size-8" />
  if (status === 'error') return <CircleAlert aria-hidden="true" className="size-8" />
  return (
    <motion.span
      aria-hidden="true"
      animate={reduce ? undefined : { rotate: 360 }}
      transition={{ duration: 2.4, ease: EASE_IN_OUT, repeat: Number.POSITIVE_INFINITY }}
      className="grid size-8 grid-cols-2 place-items-center gap-1"
    >
      <span className="size-2.5 rounded-[2px] bg-current" />
      <span className="size-2.5 rounded-[2px] bg-current opacity-55" />
      <span className="size-2.5 rounded-[2px] bg-current opacity-55" />
      <span className="size-2.5 rounded-[2px] bg-current" />
    </motion.span>
  )
}

function DitherField({ interactive, reduce, status }: { interactive: boolean; reduce: boolean; status: ImageGenerationStatus }) {
  const canHover = useHoverCapable()
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    const context = canvas?.getContext('2d')
    if (!canvas || !context) return
    let frame = 0
    let width = 0
    let height = 0
    let dotColor = 'currentColor'
    const pointer = { x: 0, y: 0, targetX: 0, targetY: 0, inside: false }
    const pointerEnabled = interactive && canHover && !reduce

    const resize = () => {
      // offsetWidth ignores the kiosk canvas scale transform, so the dots keep their size.
      width = canvas.offsetWidth || 208
      height = canvas.offsetHeight || 208
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      context.setTransform(dpr, 0, 0, dpr, 0, 0)
      dotColor = window.getComputedStyle(canvas).color
      pointer.x = width / 2
      pointer.y = height / 2
      pointer.targetX = pointer.x
      pointer.targetY = pointer.y
    }

    const draw = (time: number) => {
      context.clearRect(0, 0, width, height)
      if (!pointer.inside) {
        pointer.targetX = width / 2 + (reduce ? 0 : Math.sin(time / 1700) * width * 0.22)
        pointer.targetY = height / 2 + (reduce ? 0 : Math.cos(time / 2100) * height * 0.2)
      }
      const follow = reduce ? 1 : pointer.inside ? 0.16 : 0.045
      pointer.x += (pointer.targetX - pointer.x) * follow
      pointer.y += (pointer.targetY - pointer.y) * follow
      const radius = Math.min(width, height) * 0.38
      const columns = Math.ceil(width / DOT_GAP) + 1
      const rows = Math.ceil(height / DOT_GAP) + 1
      const offsetX = (width - (columns - 1) * DOT_GAP) / 2
      const offsetY = (height - (rows - 1) * DOT_GAP) / 2
      context.fillStyle = dotColor
      for (let row = 0; row < rows; row += 1) {
        for (let column = 0; column < columns; column += 1) {
          const anchorX = offsetX + column * DOT_GAP
          const anchorY = offsetY + row * DOT_GAP
          const deltaX = anchorX - pointer.x
          const deltaY = anchorY - pointer.y
          const distance = Math.hypot(deltaX, deltaY)
          const proximity = Math.max(0, 1 - distance / radius)
          const influence = proximity * proximity * (3 - 2 * proximity)
          const displacement = influence * influence * 20
          const directionX = distance > 0 ? deltaX / distance : 0
          const directionY = distance > 0 ? deltaY / distance : 0
          context.globalAlpha = 0.17 + influence * 0.72
          context.beginPath()
          context.arc(anchorX + directionX * displacement, anchorY + directionY * displacement, 1.5 + influence * 2.2, 0, TWO_PI)
          context.fill()
        }
      }
      context.globalAlpha = 1
      if (!reduce) frame = window.requestAnimationFrame(draw)
    }

    const handlePointerMove = (event: PointerEvent) => {
      if (!pointerEnabled) return
      const rect = canvas.getBoundingClientRect()
      pointer.inside = true
      pointer.targetX = event.clientX - rect.left
      pointer.targetY = event.clientY - rect.top
    }
    const handlePointerLeave = () => {
      pointer.inside = false
    }
    const resizeObserver = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(resize)
    resize()
    resizeObserver?.observe(canvas)
    canvas.addEventListener('pointermove', handlePointerMove, { passive: true })
    canvas.addEventListener('pointerleave', handlePointerLeave)
    draw(0)
    return () => {
      if (frame) window.cancelAnimationFrame(frame)
      resizeObserver?.disconnect()
      canvas.removeEventListener('pointermove', handlePointerMove)
      canvas.removeEventListener('pointerleave', handlePointerLeave)
    }
  }, [canHover, interactive, reduce])

  return (
    <motion.div
      aria-hidden="true"
      initial={false}
      animate={{ opacity: OVERLAY_OPACITY[status] }}
      transition={{ duration: reduce ? 0 : 0.4, ease: EASE_OUT }}
      className="absolute inset-0 overflow-hidden bg-muted"
    >
      <canvas ref={canvasRef} className="absolute inset-0 size-full text-foreground" />
    </motion.div>
  )
}

export function ImageGeneration({
  children,
  status = 'generating',
  label,
  resolution,
  aspectRatio = '2 / 3',
  interactive = true,
  statusText,
  showStatus = true,
  onRetry,
  retryText = 'Try again',
  className,
  mediaClassName,
  statusClassName,
}: ImageGenerationProps) {
  const reduce = useReducedMotion() ?? false
  const active = status === 'queued' || status === 'generating' || status === 'refining'
  const mediaState = MEDIA_STATE[status]

  return (
    <div data-slot="image-generation" data-state={status} aria-busy={active} className={cn('w-full', className)}>
      <div
        role="img"
        aria-label={label ?? statusText ?? status}
        style={{ aspectRatio }}
        className="relative isolate w-full overflow-hidden rounded-2xl bg-muted"
      >
        <motion.div
          aria-hidden={children ? undefined : true}
          initial={false}
          animate={
            reduce
              ? { opacity: mediaState.opacity }
              : { filter: mediaState.filter, opacity: mediaState.opacity, scale: mediaState.scale }
          }
          transition={reduce ? { duration: 0 } : { duration: 0.4, ease: EASE_OUT }}
          className={cn('absolute inset-0 [&>*]:size-full [&>*]:object-cover [&_img]:size-full [&_img]:object-cover', mediaClassName)}
        >
          {children}
        </motion.div>

        <AnimatePresence initial={false}>
          {active ? (
            <motion.div
              key="dither-field"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: reduce ? 0 : 0.25, ease: EASE_OUT }}
              className="absolute inset-0"
            >
              <DitherField interactive={interactive} reduce={reduce} status={status} />
            </motion.div>
          ) : null}
        </AnimatePresence>

        {resolution ? (
          <span className="absolute right-gap-sm top-gap-sm z-10 rounded-full bg-background/75 px-gap-sm py-1 font-mono text-caption tabular-nums text-muted-foreground">
            {resolution}
          </span>
        ) : null}
      </div>

      {showStatus && statusText ? (
        <div
          aria-live="polite"
          className={cn(
            'mt-gap flex items-center justify-center gap-gap-sm text-lead font-medium text-foreground',
            status === 'error' && 'text-destructive',
            statusClassName,
          )}
        >
          <DitherMark status={status} reduce={reduce} />
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.span
              key={statusText}
              initial={reduce ? false : { opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={reduce ? undefined : { opacity: 0, y: -4 }}
              transition={{ duration: reduce ? 0 : 0.15, ease: EASE_OUT }}
            >
              {statusText}
            </motion.span>
          </AnimatePresence>
        </div>
      ) : null}

      {status === 'error' && onRetry ? (
        <motion.button
          type="button"
          onClick={onRetry}
          whileTap={reduce ? undefined : { scale: 0.96 }}
          transition={SPRING_PRESS}
          className="mx-auto mt-gap flex h-touch-lg items-center gap-gap-sm rounded-full bg-primary px-gap-lg text-lead font-medium text-primary-foreground"
        >
          <RotateCcw aria-hidden="true" className="size-8" />
          {retryText}
        </motion.button>
      ) : null}
    </div>
  )
}

export default ImageGeneration
