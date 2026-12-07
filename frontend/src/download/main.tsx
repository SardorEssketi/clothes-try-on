import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '../index.css'
import { DownloadPage } from './DownloadPage'

// index.css is tuned for the kiosk (no scrolling, no text selection, no long-press menu).
// On a phone, scrolling and long-press "Save image" should work as usual.
Object.assign(document.body.style, { overflow: 'auto', userSelect: 'auto', webkitUserSelect: 'auto', webkitTouchCallout: 'default' })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <DownloadPage />
  </StrictMode>,
)
