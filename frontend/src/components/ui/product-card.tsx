/**
 * Product Card - from 21st.dev: deltacomponents/product-card
 * https://21st.dev/deltacomponents/product-card
 * Kiosk adaptation: no size cap (cards fill the grid cell), body-size type,
 * a "selected" state with an accent ring, press-to-lift kept for touch.
 * The wishlist badge is reused as the "Added" marker.
 */
import * as React from 'react'

import { cn } from '@/lib/utils'

interface ProductCardContextValue {
  animated: boolean
}
const ProductCardContext = React.createContext<ProductCardContextValue | null>(null)

function useProductCardContext() {
  const ctx = React.useContext(ProductCardContext)
  if (!ctx) throw new Error('ProductCard compound components must be used within <ProductCard>')
  return ctx
}

interface ProductCardProps extends React.ComponentProps<'div'> {
  animated?: boolean
  selected?: boolean
}

function ProductCard({ className, animated = true, selected = false, children, ...props }: ProductCardProps) {
  return (
    <ProductCardContext.Provider value={{ animated }}>
      <div
        data-slot="product-card"
        data-selected={selected || undefined}
        className={cn(
          'group/card w-full overflow-hidden rounded-xl text-body transition-transform duration-(--motion-fast) active:scale-[0.97]',
          props.onClick && 'cursor-pointer',
          className,
        )}
        {...props}
      >
        {children}
      </div>
    </ProductCardContext.Provider>
  )
}

interface ProductCardImageProps extends React.ComponentProps<'div'> {
  src: string
  alt: string
  imageClassName?: string
}

function ProductCardImage({ className, src, alt, imageClassName, children, ...props }: ProductCardImageProps) {
  const { animated } = useProductCardContext()
  return (
    <div
      data-slot="product-card-image"
      className={cn(
        'group/card-image relative aspect-square w-full overflow-hidden rounded-xl bg-card ring-inset transition-shadow duration-(--motion-fast) ease-spring',
        'group-data-[selected]/card:ring-4 group-data-[selected]/card:ring-accent',
        className,
      )}
      {...props}
    >
      <img
        data-slot="product-card-img"
        src={src}
        alt={alt}
        draggable={false}
        className={cn(
          'absolute inset-0 h-full w-full object-contain p-gap',
          animated &&
            'transition-transform duration-(--motion-slow) ease-spring group-active/card-image:-translate-y-2',
          imageClassName,
        )}
      />
      {children}
    </div>
  )
}

function ProductCardBadge({ className, children, ...props }: React.ComponentProps<'span'>) {
  return (
    <span
      data-slot="product-card-badge"
      className={cn(
        'absolute right-gap-sm top-gap-sm flex items-center gap-2 rounded-full bg-accent px-gap-sm py-1.5 text-caption font-medium text-accent-foreground',
        className,
      )}
      {...props}
    >
      {children}
    </span>
  )
}

function ProductCardContent({ className, ...props }: React.ComponentProps<'div'>) {
  return <div data-slot="product-card-content" className={cn('flex items-start justify-between gap-2 px-1 py-gap-sm', className)} {...props} />
}

function ProductCardHeader({ className, ...props }: React.ComponentProps<'div'>) {
  return <div data-slot="product-card-header" className={cn('min-w-0 flex-1', className)} {...props} />
}

function ProductCardTitle({ className, ...props }: React.ComponentProps<'h3'>) {
  return <h3 data-slot="product-card-title" className={cn('line-clamp-2 font-medium text-foreground', className)} {...props} />
}

function ProductCardSubtitle({ className, ...props }: React.ComponentProps<'p'>) {
  return <p data-slot="product-card-subtitle" className={cn('text-caption text-muted-foreground', className)} {...props} />
}

function ProductCardMetric({ className, ...props }: React.ComponentProps<'span'>) {
  return <span data-slot="product-card-metric" className={cn('shrink-0 font-medium text-foreground', className)} {...props} />
}

export {
  ProductCard,
  ProductCardImage,
  ProductCardBadge,
  ProductCardContent,
  ProductCardHeader,
  ProductCardTitle,
  ProductCardSubtitle,
  ProductCardMetric,
}
