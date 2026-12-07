/**
 * Ads playlist: upload videos and images, drag to reorder, set how long an image shows, choose the
 * screens, preview in a portrait frame, delete (the file is deleted too).
 */
import * as React from 'react'
import { Eye, Film, ImageIcon, Loader2, Monitor, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { type Ad, type Meta, ads, uploadFile } from './api'
import { Dropzone } from './Dropzone'
import {
  AD_IMAGE_TYPES,
  AD_VIDEO_TYPES,
  MAX_IMAGE_MB,
  MAX_VIDEO_MB,
  type MediaInfo,
  fmtDuration,
  fmtMB,
  inspectMedia,
} from './media'
import { ReorderList } from './ReorderList'
import { Confirm, Field, Input, Modal, Notice, ProgressBar } from './ui'

const DEFAULT_IMAGE_S = 8

/** What the kiosk shows: the whole ad, never cropped, on black, in a 9:16 portrait screen. */
function PortraitFrame({ type, src, className }: { type: Ad['type']; src: string; className?: string }) {
  return (
    <div className={cn('relative aspect-[9/16] overflow-hidden rounded-2xl bg-black ring-1 ring-border', className)}>
      {type === 'video' ? (
        <video src={src} className="size-full object-contain" autoPlay muted loop playsInline controls={false} />
      ) : (
        <img src={src} alt="" className="size-full object-contain" />
      )}
    </div>
  )
}

function ScreensPicker({ all, value, onChange }: { all: string[]; value: string[]; onChange: (v: string[]) => void }) {
  const everywhere = value.length === 0
  const chip = (on: boolean) =>
    cn('inline-flex h-9 items-center gap-1.5 rounded-full border px-3 text-sm transition-colors', on ? 'border-accent bg-accent text-accent-foreground' : 'border-border bg-card hover:bg-secondary')
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Screens">
      <button type="button" aria-pressed={everywhere} className={chip(everywhere)} onClick={() => onChange([])}>
        All screens
      </button>
      {all.map((s) => {
        const on = value.includes(s)
        return (
          <button
            key={s}
            type="button"
            aria-pressed={on}
            className={chip(on)}
            onClick={() => onChange(on ? value.filter((x) => x !== s) : [...value, s].sort())}
          >
            <Monitor className="size-3.5" aria-hidden /> {s}
          </button>
        )
      })}
      {all.length === 0 && <p className="text-xs text-muted-foreground">No screens are set up (KIOSK_DEVICES).</p>}
    </div>
  )
}

function NewAd({ file, info, meta, onCancel, onAdded }: {
  file: File
  info: MediaInfo
  meta: Meta
  onCancel: () => void
  onAdded: (a: Ad) => void
}) {
  const [duration, setDuration] = React.useState(String(DEFAULT_IMAGE_S))
  const [screens, setScreens] = React.useState<string[]>([])
  const [progress, setProgress] = React.useState<number | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const portrait = info.height > info.width
  const exact = info.width === 1080 && info.height === 1920
  const badCodec = info.type === 'video' && info.codec !== 'h264'

  const add = async () => {
    const d = Number(duration)
    if (info.type === 'image' && !(d >= 2 && d <= 300)) return setError('Show an image for 2 to 300 seconds.')
    setError(null)
    setProgress(0)
    try {
      const url = await uploadFile(file, 'ads', file.name.replace(/\.[^.]+$/, ''), setProgress)
      onAdded(await ads.create({ type: info.type, file_url: url, duration_s: info.type === 'image' ? d : null, screens }))
    } catch (e) {
      setError(e instanceof Error ? `Not added: ${e.message}` : 'Not added.')
      setProgress(null)
    }
  }

  return (
    <div className="grid gap-5 rounded-3xl border border-border bg-card p-4 sm:grid-cols-[200px_1fr] sm:p-5">
      <PortraitFrame type={info.type} src={info.url} className="mx-auto w-40 sm:w-full" />
      <div className="flex flex-col gap-4">
        <div>
          <p className="truncate font-medium">{file.name}</p>
          <p className="text-sm text-muted-foreground">
            {info.type === 'video' ? 'Video' : 'Image'} · {info.width} × {info.height}
            {info.duration_s ? ` · ${fmtDuration(info.duration_s)}` : ''} · {fmtMB(file.size)}
          </p>
        </div>
        {badCodec && (
          <Notice tone="error">
            This video is {info.codec ? info.codec.toUpperCase() : 'not H.264'}. Export it again as MP4 with the H.264 codec so every screen
            can play it.
          </Notice>
        )}
        {!exact && !badCodec && (
          <Notice>
            {portrait ? 'Portrait, ' : 'Landscape: '}
            {info.width} × {info.height}. The screen is 1080 × 1920; the ad is shown whole, with black bars where it does not fill the screen.
          </Notice>
        )}
        {info.type === 'image' ? (
          <Field label="Show for (seconds)" htmlFor="ad-dur" className="max-w-40">
            <Input id="ad-dur" type="number" min={2} max={300} step={1} value={duration} onChange={(e) => setDuration(e.target.value)} />
          </Field>
        ) : (
          <p className="text-sm text-muted-foreground">Videos play to the end, without sound.</p>
        )}
        {meta.storage !== 'local' && (
          <Field label="Show on">
            <ScreensPicker all={meta.screens} value={screens} onChange={setScreens} />
          </Field>
        )}
        {progress !== null && <ProgressBar value={progress} label="Uploading" />}
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="ghost" size="lg" className="rounded-xl" onClick={onCancel} disabled={progress !== null}>
            Cancel
          </Button>
          <Button size="lg" className="rounded-xl" onClick={add} disabled={progress !== null || badCodec}>
            {progress !== null && <Loader2 className="animate-spin" />} Add to playlist
          </Button>
        </div>
      </div>
    </div>
  )
}

function Thumb({ ad }: { ad: Ad }) {
  return (
    <div className="h-16 w-9 shrink-0 overflow-hidden rounded-[6px] bg-black">
      {ad.type === 'video' ? (
        <video src={`${ad.file_url}#t=0.5`} preload="metadata" muted playsInline className="size-full object-cover" />
      ) : (
        <img src={ad.file_url} alt="" loading="lazy" className="size-full object-cover" />
      )}
    </div>
  )
}

function DurationInput({ ad, onSaved }: { ad: Ad; onSaved: (a: Ad) => void }) {
  const [v, setV] = React.useState(String(ad.duration_s ?? DEFAULT_IMAGE_S))
  const [bad, setBad] = React.useState(false)
  const save = async () => {
    const d = Number(v)
    if (!(d >= 2 && d <= 300)) return setBad(true)
    setBad(false)
    if (d !== ad.duration_s) onSaved(await ads.update(ad.id, { duration_s: d }))
  }
  return (
    <label className="flex items-center gap-1.5 text-sm text-muted-foreground">
      <Input
        type="number"
        min={2}
        max={300}
        value={v}
        aria-label="Seconds this image shows"
        aria-invalid={bad || undefined}
        onChange={(e) => setV(e.target.value)}
        onBlur={() => void save()}
        onKeyDown={(e) => e.key === 'Enter' && (e.currentTarget as HTMLInputElement).blur()}
        onPointerDown={(e) => e.stopPropagation()}
        className="h-9 w-16 px-2 text-center"
      />
      s
    </label>
  )
}

export function AdsPage({ meta }: { meta: Meta }) {
  const [items, setItems] = React.useState<Ad[] | null>(null)
  const [picked, setPicked] = React.useState<{ file: File; info: MediaInfo } | null>(null)
  const [preview, setPreview] = React.useState<Ad | null>(null)
  const [screensFor, setScreensFor] = React.useState<Ad | null>(null)
  const [screensDraft, setScreensDraft] = React.useState<string[]>([])
  const [deleting, setDeleting] = React.useState<Ad | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    ads.list().then((r) => setItems(r.ads), () => setError('Could not load the playlist.'))
  }, [])

  const replace = (a: Ad) => setItems((xs) => xs?.map((x) => (x.id === a.id ? a : x)) ?? xs)

  const pick = async (file: File) => {
    setError(null)
    if (AD_IMAGE_TYPES.includes(file.type) && file.size > MAX_IMAGE_MB * 1024 * 1024) return setError(`Images can be up to ${MAX_IMAGE_MB} MB.`)
    try {
      setPicked({ file, info: await inspectMedia(file) })
    } catch {
      setError('This file cannot be played in the browser. Videos must be MP4 (H.264).')
    }
  }

  const commitOrder = async (next: Ad[]) => {
    try {
      setItems((await ads.reorder(next.map((a) => a.id))).ads)
    } catch {
      setError('The new order was not saved. Reload and try again.')
    }
  }

  const remove = async () => {
    if (!deleting) return
    setBusy(true)
    try {
      await ads.remove(deleting.id)
      setItems((xs) => xs?.filter((x) => x.id !== deleting.id) ?? xs)
      setDeleting(null)
    } catch {
      setError('Could not delete it. Try again.')
    } finally {
      setBusy(false)
    }
  }

  const screensLabel = (a: Ad) => (a.screens.length ? a.screens.join(', ') : 'All screens')

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Ads</h1>
        <p className="text-sm text-muted-foreground">
          The screens play these in order while nobody is in front of them. Videos play to the end without sound.
        </p>
      </div>

      {error && <Notice tone="error">{error}</Notice>}
      {!meta.blob && <Notice tone="error">Vercel Blob is not connected to this project, so files cannot be uploaded yet.</Notice>}

      {picked ? (
        <NewAd
          file={picked.file}
          info={picked.info}
          meta={meta}
          onCancel={() => setPicked(null)}
          onAdded={(a) => {
            setItems((xs) => [...(xs ?? []), a])
            setPicked(null)
          }}
        />
      ) : (
        <Dropzone
          accept={[...AD_VIDEO_TYPES, ...AD_IMAGE_TYPES]}
          maxMB={MAX_VIDEO_MB}
          onFile={(f) => void pick(f)}
          title="Add a video or an image"
          hint={`MP4 video (H.264) up to ${MAX_VIDEO_MB} MB, or JPG, PNG, WebP up to ${MAX_IMAGE_MB} MB. Best: portrait 1080 × 1920.`}
          className="[&>div]:min-h-40"
        />
      )}

      {items === null ? (
        <Loader2 className="mx-auto mt-10 size-6 animate-spin text-muted-foreground" />
      ) : items.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-border px-6 py-12 text-center text-sm text-muted-foreground">
          No ads yet. Without ads the screens show “Stand here to try on”.
        </div>
      ) : (
        <ReorderList
          items={items}
          getId={(a) => a.id}
          getLabel={(a) => `${a.type === 'video' ? 'Video' : 'Image'} ${items.indexOf(a) + 1}`}
          onReorder={setItems}
          onCommit={(next) => void commitOrder(next)}
          label="Ads playlist"
        >
          {(a) => (
            <div className="flex items-center gap-3">
              <span className="w-5 shrink-0 text-center text-sm text-muted-foreground tabular-nums">{items.indexOf(a) + 1}</span>
              <Thumb ad={a} />
              <div className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-row sm:items-center sm:gap-4">
                <span className="inline-flex items-center gap-1.5 text-sm font-medium">
                  {a.type === 'video' ? <Film className="size-4" aria-hidden /> : <ImageIcon className="size-4" aria-hidden />}
                  {a.type === 'video' ? 'Video · to the end' : 'Image'}
                </span>
                {a.type === 'image' && <DurationInput ad={a} onSaved={replace} />}
                {/* The PC is one screen: nothing to choose. */}
                {meta.storage !== 'local' && (
                  <button
                    type="button"
                    onPointerDown={(e) => e.stopPropagation()}
                    onClick={() => {
                      setScreensFor(a)
                      setScreensDraft(a.screens)
                    }}
                    className="inline-flex w-fit items-center gap-1.5 rounded-full border border-border px-2.5 py-1 text-xs text-muted-foreground hover:bg-secondary hover:text-foreground"
                  >
                    <Monitor className="size-3.5" aria-hidden /> {screensLabel(a)}
                  </button>
                )}
              </div>
              <Button variant="ghost" size="icon-lg" aria-label="Preview" onPointerDown={(e) => e.stopPropagation()} onClick={() => setPreview(a)}>
                <Eye />
              </Button>
              <Button
                variant="ghost"
                size="icon-lg"
                aria-label="Delete"
                className="text-destructive hover:text-destructive"
                onPointerDown={(e) => e.stopPropagation()}
                onClick={() => setDeleting(a)}
              >
                <Trash2 />
              </Button>
            </div>
          )}
        </ReorderList>
      )}

      <Modal open={preview !== null} onOpenChange={(v) => !v && setPreview(null)} title="Preview on the screen">
        {preview && (
          <div className="flex flex-col items-center gap-3">
            <PortraitFrame type={preview.type} src={preview.file_url} className="w-full max-w-[min(20rem,calc((100svh-12rem)*9/16))]" />
            <p className="text-sm text-muted-foreground">
              {preview.type === 'video' ? 'Plays to the end, muted.' : `Shows for ${preview.duration_s} s.`}
              {meta.storage !== 'local' && ` ${screensLabel(preview)}.`}
            </p>
          </div>
        )}
      </Modal>

      <Modal
        open={screensFor !== null}
        onOpenChange={(v) => !v && setScreensFor(null)}
        title="Show on which screens?"
        footer={
          <Button
            size="lg"
            className="rounded-xl"
            onClick={async () => {
              if (!screensFor) return
              try {
                replace(await ads.update(screensFor.id, { screens: screensDraft }))
                setScreensFor(null)
              } catch {
                setError('Could not save the screens. Try again.')
              }
            }}
          >
            Save
          </Button>
        }
      >
        <ScreensPicker all={meta.screens} value={screensDraft} onChange={setScreensDraft} />
      </Modal>

      <Confirm
        open={deleting !== null}
        onOpenChange={(v) => !v && setDeleting(null)}
        title="Delete this ad?"
        body="It leaves the playlist on every screen and the file is deleted. This cannot be undone."
        confirmLabel={busy ? 'Deleting…' : 'Delete'}
        onConfirm={() => void remove()}
        busy={busy}
      />
    </div>
  )
}
