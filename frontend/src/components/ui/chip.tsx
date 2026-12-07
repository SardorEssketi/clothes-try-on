/**
 * Chip - from 21st.dev: preetsuthar17/chip (HextaUI)
 * https://21st.dev/preetsuthar17/chip
 * Kiosk adaptation: 64px tall, caption-size text, the dismiss button is a full 64px target,
 * pressed states instead of hover.
 */
import * as React from 'react'
import { cva, type VariantProps } from 'class-variance-authority'
import { type LucideIcon, X } from 'lucide-react'

import { cn } from '@/lib/utils'

const chipVariants = cva(
  'inline-flex h-touch items-center rounded-full border text-caption font-medium transition-colors',
  {
    variants: {
      variant: {
        default: 'border-transparent bg-primary text-primary-foreground',
        secondary: 'border-transparent bg-secondary text-secondary-foreground',
        outline: 'border-border bg-card text-foreground',
        accent: 'border-transparent bg-accent text-accent-foreground',
      },
    },
    defaultVariants: { variant: 'default' },
  },
)

export interface ChipProps extends React.HTMLAttributes<HTMLDivElement>, VariantProps<typeof chipVariants> {
  icon?: LucideIcon
  dismissible?: boolean
  onDismiss?: () => void
  dismissLabel?: string
}

const Chip = React.forwardRef<HTMLDivElement, ChipProps>(
  ({ className, variant, icon: Icon, dismissible = false, onDismiss, dismissLabel = 'Remove', children, ...props }, ref) => (
    <div ref={ref} className={cn(chipVariants({ variant }), dismissible ? 'pl-gap pr-0' : 'px-gap', 'gap-2', className)} {...props}>
      {Icon && <Icon className="size-7 shrink-0" />}
      <span className="truncate">{children}</span>
      {dismissible && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            onDismiss?.()
          }}
          className="flex size-touch shrink-0 items-center justify-center rounded-full transition-colors active:bg-foreground/15"
          aria-label={dismissLabel}
        >
          <X className="size-7" />
        </button>
      )}
    </div>
  ),
)
Chip.displayName = 'Chip'

export { Chip, chipVariants }
