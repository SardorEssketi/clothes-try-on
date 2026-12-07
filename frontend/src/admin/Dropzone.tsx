/**
 * Pick or drop one file. Adapted from 21st.dev "File Dropzone" (joyco,
 * https://21st.dev/@joyco/components/file-dropzone): same drop area, type and size checks and error
 * line, restyled to the kiosk's tokens, single file, no upload logic (the caller does that).
 */
import * as React from 'react'
import { AlertCircle, ImageIcon, Upload } from 'lucide-react'

import { cn } from '@/lib/utils'

export function Dropzone({ accept, maxMB, onFile, title, hint, className }: {
  accept: string[]
  maxMB: number
  onFile: (f: File) => void
  title: string
  hint: string
  className?: string
}) {
  const input = React.useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  const take = (files: FileList | null) => {
    const f = files?.[0]
    if (!f) return
    if (!accept.includes(f.type)) return setError(`This file type is not accepted (${f.type || 'unknown'}).`)
    if (f.size > maxMB * 1024 * 1024) return setError(`The file is larger than ${maxMB} MB.`)
    setError(null)
    onFile(f)
  }

  return (
    <div className={cn('flex flex-col gap-2', className)}>
      <div
        data-dragging={dragging || undefined}
        onDragEnter={(e) => (e.preventDefault(), setDragging(true))}
        onDragOver={(e) => e.preventDefault()}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          take(e.dataTransfer.files)
        }}
        className="flex min-h-52 flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-input bg-card p-6 text-center transition-colors data-[dragging=true]:border-accent data-[dragging=true]:bg-accent/5"
      >
        <div aria-hidden className="grid size-11 place-items-center rounded-full border border-border bg-background">
          <ImageIcon className="size-4 opacity-60" />
        </div>
        <p className="text-sm font-medium">{title}</p>
        <p className="text-xs text-muted-foreground">{hint}</p>
        <button
          type="button"
          onClick={() => input.current?.click()}
          className="mt-2 inline-flex h-10 items-center gap-2 rounded-xl border border-border bg-background px-4 text-sm font-medium hover:bg-secondary"
        >
          <Upload className="size-4 opacity-70" aria-hidden />
          Choose file
        </button>
        <input
          ref={input}
          type="file"
          accept={accept.join(',')}
          className="sr-only"
          aria-label={title}
          onChange={(e) => {
            take(e.target.files)
            e.target.value = ''
          }}
        />
      </div>
      {error && (
        <p role="alert" className="flex items-center gap-1.5 text-xs text-destructive">
          <AlertCircle className="size-3.5 shrink-0" />
          {error}
        </p>
      )}
    </div>
  )
}
