import { useEffect, useRef, useState } from 'react'

/**
 * Idle reset: after `timeoutS` without a touch, call `onReset`. For the last `warnS` seconds,
 * `warning` holds the seconds left so the UI can ask "Are you still there?".
 * Any touch restarts the timer. Inactive while `enabled` is false.
 */
export function useIdleReset(enabled: boolean, timeoutS: number, onReset: () => void, warnS = 10) {
  const [left, setLeft] = useState(timeoutS)
  const resetRef = useRef(onReset)
  resetRef.current = onReset

  useEffect(() => {
    if (!enabled) return
    setLeft(timeoutS)
    const touch = () => setLeft(timeoutS)
    window.addEventListener('pointerdown', touch, { capture: true })
    const id = setInterval(() => setLeft((s) => s - 1), 1000)
    return () => {
      window.removeEventListener('pointerdown', touch, { capture: true })
      clearInterval(id)
    }
  }, [enabled, timeoutS])

  useEffect(() => {
    if (enabled && left <= 0) resetRef.current()
  }, [enabled, left])

  return { warning: enabled && left > 0 && left <= warnS ? left : null, dismiss: () => setLeft(timeoutS) }
}
