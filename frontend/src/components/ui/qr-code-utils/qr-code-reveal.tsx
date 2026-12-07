/**
 * Reveal helper for the 21st "QR Code" component (kevingirelli/qr-code), written locally:
 * the modules scale up from the centre on first paint. Reduced motion shows the code at once.
 */
import type { ReactNode } from 'react'
import { motion, useReducedMotion } from 'motion/react'

export function QRCodeReveal({
  total,
  duration = 800,
  children,
}: {
  total: number
  trigger: 'load' | 'in-view'
  duration?: number
  children: ReactNode
}) {
  const reduce = useReducedMotion()
  if (reduce) return <>{children}</>
  return (
    <motion.g
      initial={{ opacity: 0, scale: 0.6 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: duration / 1000, ease: [0.22, 1, 0.36, 1] }}
      style={{ originX: `${total / 2}px`, originY: `${total / 2}px`, transformBox: 'view-box' }}
    >
      {children}
    </motion.g>
  )
}
