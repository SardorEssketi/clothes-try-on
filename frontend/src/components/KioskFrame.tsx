import { useEffect, useState, type ReactNode } from 'react'

/**
 * Renders children on a fixed 1080x1920 portrait canvas, scaled to fit the window.
 * On the real kiosk screen the scale is 1; on a dev laptop it shrinks to fit.
 */
export function KioskFrame({ children }: { children: ReactNode }) {
  const [scale, setScale] = useState(1)

  useEffect(() => {
    const fit = () => setScale(Math.min(window.innerWidth / 1080, window.innerHeight / 1920))
    fit()
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [])

  return (
    <div className="flex h-full w-full items-center justify-center bg-foreground">
      <div
        id="kiosk-canvas"
        className="relative overflow-hidden bg-background"
        style={{ width: 1080, height: 1920, transform: `scale(${scale})`, transformOrigin: 'center', flex: 'none' }}
      >
        {children}
      </div>
    </div>
  )
}
