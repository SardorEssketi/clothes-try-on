/** True when the device has a fine pointer that can hover (false on the touchscreen kiosk). Written locally. */
import { useEffect, useState } from 'react'

const QUERY = '(hover: hover) and (pointer: fine)'

export function useHoverCapable(): boolean {
  const [capable, setCapable] = useState(() => typeof window !== 'undefined' && window.matchMedia(QUERY).matches)
  useEffect(() => {
    const mq = window.matchMedia(QUERY)
    const on = () => setCapable(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return capable
}
