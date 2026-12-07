/**
 * Add or edit one product: photo (cleaned in the browser, before/after, "keep original"), then the
 * details. Files go straight from the browser to Vercel Blob; the API only stores their URLs.
 */
import * as React from 'react'
import { Crosshair, Loader2, RotateCcw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { type AdminProduct, type Gender, type Meta, type ProductInput, admin, uploadFile } from './api'
import { type Cutout, cutOut, isModelCached, loadPhoto } from './cutout'
import { Dropzone } from './Dropzone'
import { ImageCompare } from './ImageCompare'
import { Field, Input, Modal, Notice, ProgressBar, Segmented, Select, Switch } from './ui'

const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']

type Photo = {
  file: File
  url: string
  canvas: HTMLCanvasElement
  point: { x: number; y: number }
  cut: Cutout | null
  keepOriginal: boolean
  error: string | null
}

const list = (s: string) => s.split(',').map((x) => x.trim()).filter(Boolean)

export function ProductEditor({ open, onOpenChange, meta, product, onSaved }: {
  open: boolean
  onOpenChange: (v: boolean) => void
  meta: Meta
  product: AdminProduct | null // null = new
  onSaved: (p: AdminProduct) => void
}) {
  const [name, setName] = React.useState('')
  const [category, setCategory] = React.useState(meta.categories[0]?.id ?? 'top')
  const [gender, setGender] = React.useState<Gender>('women')
  const [type, setType] = React.useState('')
  const [colours, setColours] = React.useState('')
  const [sizes, setSizes] = React.useState('')
  const [visible, setVisible] = React.useState(true)
  const [photo, setPhoto] = React.useState<Photo | null>(null)
  const [cleaning, setCleaning] = React.useState(false)
  const [modelProgress, setModelProgress] = React.useState<number | null>(null)
  const [saving, setSaving] = React.useState<number | null>(null)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    if (!open) return
    setName(product?.name ?? '')
    setCategory(product?.category ?? meta.categories[0]?.id ?? 'top')
    setGender(product?.gender ?? 'women')
    setType(product?.type ?? '')
    setColours(product?.colours.join(', ') ?? '')
    setSizes(product?.sizes.join(', ') ?? '')
    setVisible(product?.visible ?? true)
    setPhoto(null)
    setError(null)
    setSaving(null)
  }, [open, product, meta.categories])

  const clean = async (p: Photo) => {
    setCleaning(true)
    const cached = await isModelCached()
    if (!cached) setModelProgress(0)
    try {
      const cut = await cutOut(p.canvas, p.point.x, p.point.y, (l, t) => setModelProgress((l / t) * 100))
      setPhoto((cur) => {
        if (cur?.cut) URL.revokeObjectURL(cur.cut.url)
        return cur && cur.file === p.file ? { ...cur, point: p.point, cut, error: null } : cur
      })
    } catch (e) {
      const msg = e instanceof Error && e.message.includes('nothing found')
        ? 'Nothing was found at that point. Tap on the product in the photo.'
        : 'Cleaning did not work on this photo. You can keep the original.'
      setPhoto((cur) => (cur && cur.file === p.file ? { ...cur, point: p.point, cut: null, error: msg } : cur))
    } finally {
      setCleaning(false)
      setModelProgress(null)
    }
  }

  const choose = async (file: File) => {
    const canvas = await loadPhoto(file).catch(() => null)
    if (!canvas) return setError('This photo could not be opened.')
    const p: Photo = { file, url: URL.createObjectURL(file), canvas, point: { x: 0.5, y: 0.5 }, cut: null, keepOriginal: false, error: null }
    setPhoto(p)
    setError(null)
    void clean(p)
  }

  const repoint = (e: React.MouseEvent<HTMLImageElement>) => {
    if (!photo || cleaning) return
    const r = e.currentTarget.getBoundingClientRect()
    // The image is object-contain in a square box: map the tap to the photo itself.
    const k = Math.min(r.width / photo.canvas.width, r.height / photo.canvas.height)
    const w = photo.canvas.width * k
    const h = photo.canvas.height * k
    const x = (e.clientX - r.left - (r.width - w) / 2) / w
    const y = (e.clientY - r.top - (r.height - h) / 2) / h
    if (x < 0 || x > 1 || y < 0 || y > 1) return
    void clean({ ...photo, point: { x, y } })
  }

  const save = async () => {
    if (!product && !photo) return setError('Choose a photo first.')
    if (photo && !photo.keepOriginal && !photo.cut) return setError('Use "Keep original", or tap the product so it can be cleaned.')
    setError(null)
    setSaving(0)
    try {
      const base = (name || type || category).trim()
      const fields: Partial<ProductInput> = {
        name: name.trim() || null,
        category,
        gender,
        type: type.trim() || null,
        colours: list(colours),
        sizes: list(sizes),
        visible,
      }
      if (photo) {
        const twoFiles = !photo.keepOriginal
        const original = await uploadFile(photo.file, 'products', `${base}-original`, (pc) => setSaving(twoFiles ? pc / 2 : pc))
        const cleaned = twoFiles ? await uploadFile(photo.cut!.blob, 'products', base, (pc) => setSaving(50 + pc / 2)) : original
        fields.photo_url = cleaned
        fields.original_photo_url = original
      }
      setSaving(100)
      const saved = product
        ? await admin.updateProduct(product.id, fields)
        : await admin.createProduct(fields as ProductInput)
      onSaved(saved)
      onOpenChange(false)
    } catch (e) {
      setError(e instanceof Error ? `Not saved: ${e.message}` : 'Not saved.')
    } finally {
      setSaving(null)
    }
  }

  const categoryLabel = (id: string) => meta.categories.find((c) => c.id === id)?.labels.en ?? id
  const suggestions = meta.types[category] ?? []

  return (
    <Modal
      open={open}
      onOpenChange={(v) => saving === null && onOpenChange(v)}
      title={product ? 'Edit product' : 'Add product'}
      wide
      footer={
        <>
          <Button variant="ghost" size="lg" onClick={() => onOpenChange(false)} disabled={saving !== null}>
            Cancel
          </Button>
          <Button size="lg" onClick={save} disabled={saving !== null || cleaning} className="min-w-28 rounded-xl">
            {saving !== null ? <Loader2 className="animate-spin" /> : null}
            {product ? 'Save changes' : 'Add product'}
          </Button>
        </>
      }
    >
      <div className="grid gap-6 md:grid-cols-[1.1fr_1fr]">
        {/* ---- photo ---- */}
        <section className="flex flex-col gap-3" aria-label="Photo">
          {!photo && product && (
            <div className="flex flex-col gap-3">
              <img src={product.photo_url} alt="" className="aspect-square w-full rounded-2xl border border-border bg-white object-contain" />
              <Dropzone accept={PHOTO_TYPES} maxMB={15} onFile={choose} title="Replace the photo" hint="JPG, PNG or WebP, up to 15 MB" className="[&>div]:min-h-0" />
            </div>
          )}
          {!photo && !product && (
            <Dropzone accept={PHOTO_TYPES} maxMB={15} onFile={choose} title="Product photo" hint="JPG, PNG or WebP, up to 15 MB. The product alone or worn; one product per photo." />
          )}
          {photo && (
            <>
              {photo.cut && !photo.keepOriginal ? (
                <ImageCompare before={photo.url} after={photo.cut.url} beforeLabel="Original" afterLabel="Cleaned" />
              ) : (
                <div className="relative grid aspect-square place-items-center overflow-hidden rounded-2xl border border-border bg-white">
                  <img src={photo.url} alt="Original" className="size-full object-contain" />
                  {cleaning && (
                    <div className="absolute inset-0 grid place-items-center bg-background/60">
                      <Loader2 className="size-8 animate-spin text-muted-foreground" />
                    </div>
                  )}
                </div>
              )}
              {modelProgress !== null && <ProgressBar value={modelProgress} label="Downloading the cleaning tool (6 MB, first time only)" />}
              {cleaning && modelProgress === null && <p className="text-sm text-muted-foreground">Cleaning the background…</p>}
              {photo.error && <Notice tone="error">{photo.error}</Notice>}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant={photo.keepOriginal ? 'default' : 'outline'}
                  size="lg"
                  className="rounded-xl"
                  onClick={() => setPhoto({ ...photo, keepOriginal: !photo.keepOriginal })}
                  aria-pressed={photo.keepOriginal}
                >
                  {photo.keepOriginal ? 'Keeping the original' : 'Keep original'}
                </Button>
                <Button variant="ghost" size="lg" className="rounded-xl" onClick={() => setPhoto(null)}>
                  <RotateCcw /> Other photo
                </Button>
              </div>

              {!photo.keepOriginal && (
                <div className="flex gap-3 rounded-2xl border border-border bg-card p-3">
                  <div className="relative size-24 shrink-0">
                    <img
                      src={photo.url}
                      alt="Tap the product"
                      onClick={repoint}
                      className={cn('size-full cursor-crosshair rounded-xl bg-white object-contain', cleaning && 'opacity-50')}
                    />
                    <Marker photo={photo} />
                  </div>
                  <p className="text-sm text-muted-foreground">
                    <Crosshair className="mr-1 inline size-4 align-text-bottom" aria-hidden />
                    Wrong part cut out? Tap the product on this small photo to clean it again.
                  </p>
                </div>
              )}
            </>
          )}
        </section>

        {/* ---- details ---- */}
        <section className="flex flex-col gap-4" aria-label="Details">
          <Field label="Name (optional)" htmlFor="p-name" hint="Shown on the kiosk; empty shows the category.">
            <Input id="p-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder="e.g. Linen shirt" />
          </Field>
          <Field label="Category" htmlFor="p-cat">
            <Select id="p-cat" value={category} onChange={(e) => setCategory(e.target.value)}>
              {meta.categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {categoryLabel(c.id)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="For">
            <Segmented<Gender>
              label="For"
              value={gender}
              onChange={setGender}
              options={[
                { value: 'women', label: 'Women' },
                { value: 'men', label: 'Men' },
                { value: 'unisex', label: 'Both' },
              ]}
            />
          </Field>
          <Field
            label="Type (optional)"
            htmlFor="p-type"
            hint={category === 'accessories' ? 'Tells the try-on where it is worn: scarf, belt, watch, necklace, tie…' : 'Helps the try-on: e.g. jeans, hoodie, sneakers.'}
          >
            <Input id="p-type" list="p-type-list" value={type} maxLength={60} onChange={(e) => setType(e.target.value)} />
            <datalist id="p-type-list">
              {suggestions.map((s) => (
                <option key={s} value={s} />
              ))}
            </datalist>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Colours (optional)" htmlFor="p-col" hint="Comma separated">
              <Input id="p-col" value={colours} onChange={(e) => setColours(e.target.value)} placeholder="black, white" />
            </Field>
            <Field label="Sizes (optional)" htmlFor="p-size" hint="Comma separated">
              <Input id="p-size" value={sizes} onChange={(e) => setSizes(e.target.value)} placeholder="S, M, L" />
            </Field>
          </div>
          <div className="flex items-center justify-between rounded-2xl border border-border bg-card px-4 py-3">
            <div>
              <p className="text-sm font-medium">Show on the kiosk</p>
              <p className="text-xs text-muted-foreground">Hidden products stay here but visitors don't see them.</p>
            </div>
            <Switch checked={visible} onChange={setVisible} label="Show on the kiosk" />
          </div>
          {saving !== null && <ProgressBar value={saving} label="Uploading" />}
          {error && <Notice tone="error">{error}</Notice>}
        </section>
      </div>
    </Modal>
  )
}

function Marker({ photo }: { photo: Photo }) {
  const k = Math.min(1, photo.canvas.height / photo.canvas.width)
  const kw = Math.min(1, photo.canvas.width / photo.canvas.height)
  // position of the point inside the object-contain box (percent of the 96px square)
  const left = 50 + (photo.point.x - 0.5) * 100 * kw
  const top = 50 + (photo.point.y - 0.5) * 100 * k
  return (
    <span
      aria-hidden
      className="pointer-events-none absolute size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-accent shadow"
      style={{ left: `${left}%`, top: `${top}%` }}
    />
  )
}
