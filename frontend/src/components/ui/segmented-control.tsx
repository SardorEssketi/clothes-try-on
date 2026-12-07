/**
 * Segmented control - from 21st.dev: balick/segmented-control
 * https://21st.dev/balick/segmented-control
 * Kiosk adaptation: 64px+ segments, body-size text, visible pressed state, no hover-only styling.
 */
import * as React from 'react'
import { motion, useReducedMotion } from 'motion/react'

import { cn } from '@/lib/utils'

export interface SegmentedControlOption<T extends string> {
  value: T
  label: React.ReactNode
  badge?: React.ReactNode
}

export interface SegmentedControlProps<T extends string>
  extends Omit<React.ComponentProps<'div'>, 'onChange' | 'defaultValue'> {
  value: T
  onValueChange: (value: T) => void
  options: SegmentedControlOption<T>[]
  /** Size of each segment: "md" = 64px (language switch), "lg" = 96px (section choice). */
  size?: 'md' | 'lg'
}

export function SegmentedControl<T extends string>({
  value,
  onValueChange,
  options,
  size = 'md',
  className,
  ...props
}: SegmentedControlProps<T>) {
  const pillId = React.useId()
  const reduceMotion = useReducedMotion()

  return (
    <div role="radiogroup" className={cn('inline-flex rounded-full border bg-muted/60 p-1.5', className)} {...props}>
      {options.map((option) => {
        const selected = option.value === value
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onValueChange(option.value)}
            className={cn(
              'relative flex-1 cursor-pointer rounded-full font-medium transition-[color,transform] duration-(--motion-fast) active:scale-95',
              size === 'md' ? 'h-touch min-w-touch px-gap text-caption' : 'h-touch-lg px-gap-lg text-lead',
              selected ? 'text-primary-foreground' : 'text-muted-foreground active:text-foreground',
            )}
          >
            {selected && (
              <motion.span
                layoutId={pillId}
                transition={reduceMotion ? { duration: 0 } : { type: 'spring', bounce: 0.2, duration: 0.4 }}
                className="absolute inset-0 rounded-full bg-primary"
              />
            )}
            <span className="relative flex items-center justify-center gap-2">
              {option.label}
              {option.badge && (
                <span
                  className={cn(
                    'rounded-full px-2.5 py-0.5 text-caption',
                    selected ? 'bg-primary-foreground/20' : 'bg-foreground/10 text-foreground',
                  )}
                >
                  {option.badge}
                </span>
              )}
            </span>
          </button>
        )
      })}
    </div>
  )
}

export default SegmentedControl
