/** Product list: filter by category and gender, add, edit, hide/show, delete (with confirmation). */
import * as React from 'react'
import { Loader2, Pencil, Plus, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { type AdminProduct, type Meta, admin } from './api'
import { ProductEditor } from './ProductEditor'
import { Confirm, Notice, Segmented, Select, Switch } from './ui'

const GENDER_LABEL: Record<string, string> = { women: 'Women', men: 'Men', unisex: 'Both' }

export function ProductsPage({ meta }: { meta: Meta }) {
  const [items, setItems] = React.useState<AdminProduct[] | null>(null)
  const [category, setCategory] = React.useState('')
  const [gender, setGender] = React.useState<'' | 'women' | 'men' | 'unisex'>('')
  const [editing, setEditing] = React.useState<AdminProduct | null | undefined>(undefined) // undefined = closed, null = new
  const [deleting, setDeleting] = React.useState<AdminProduct | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  const load = React.useCallback(async () => {
    try {
      setItems((await admin.products({ category, gender })).products)
      setError(null)
    } catch {
      setError('Could not load the products.')
    }
  }, [category, gender])

  React.useEffect(() => {
    void load()
  }, [load])

  const label = (id: string) => meta.categories.find((c) => c.id === id)?.labels.en ?? id

  const toggle = async (p: AdminProduct, visible: boolean) => {
    setItems((xs) => xs?.map((x) => (x.id === p.id ? { ...x, visible } : x)) ?? xs)
    try {
      await admin.updateProduct(p.id, { visible })
    } catch {
      setItems((xs) => xs?.map((x) => (x.id === p.id ? { ...x, visible: !visible } : x)) ?? xs)
      setError('Could not change it. Try again.')
    }
  }

  const remove = async () => {
    if (!deleting) return
    setBusy(true)
    try {
      await admin.deleteProduct(deleting.id)
      setItems((xs) => xs?.filter((x) => x.id !== deleting.id) ?? xs)
      setDeleting(null)
    } catch {
      setError('Could not delete it. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Products</h1>
          <p className="text-sm text-muted-foreground">
            {items ? `${items.length} shown · the kiosk shows visible ones in this order` : 'Loading…'}
          </p>
        </div>
        <Button size="lg" className="h-11 rounded-xl px-4" onClick={() => setEditing(null)}>
          <Plus /> Add product
        </Button>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row">
        <Select aria-label="Filter by category" value={category} onChange={(e) => setCategory(e.target.value)} className="sm:w-56">
          <option value="">All categories</option>
          {meta.categories.map((c) => (
            <option key={c.id} value={c.id}>
              {label(c.id)}
            </option>
          ))}
        </Select>
        <div className="sm:w-80">
          <Segmented<'' | 'women' | 'men' | 'unisex'>
            label="Filter by who it is for"
            value={gender}
            onChange={setGender}
            options={[
              { value: '', label: 'All' },
              { value: 'women', label: 'Women' },
              { value: 'men', label: 'Men' },
              { value: 'unisex', label: 'Both' },
            ]}
          />
        </div>
      </div>

      {error && <Notice tone="error">{error}</Notice>}
      {!meta.blob && (
        <Notice tone="error">Vercel Blob is not connected to this project, so photos cannot be uploaded yet.</Notice>
      )}

      {items === null ? (
        <div className="grid place-items-center py-20 text-muted-foreground">
          <Loader2 className="size-6 animate-spin" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-border px-6 py-16 text-center text-sm text-muted-foreground">
          No products here yet.
        </div>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {items.map((p) => (
            <li key={p.id} className={cn('flex flex-col overflow-hidden rounded-3xl border border-border bg-card', !p.visible && 'opacity-60')}>
              <div className="relative aspect-square bg-white">
                <img src={p.photo_url} alt="" loading="lazy" className="size-full object-contain" />
                {!p.visible && (
                  <span className="absolute top-2 left-2 rounded-full bg-foreground/80 px-2 py-0.5 text-xs font-medium text-background">Hidden</span>
                )}
              </div>
              <div className="flex flex-1 flex-col gap-1 p-3">
                <p className="truncate text-sm font-medium">{p.name || label(p.category)}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {GENDER_LABEL[p.gender]} · {label(p.category)}
                  {p.type ? ` · ${p.type}` : ''}
                </p>
                <div className="mt-auto flex items-center justify-between gap-1 pt-2">
                  <Switch checked={p.visible} onChange={(v) => void toggle(p, v)} label={`Show ${p.name || label(p.category)} on the kiosk`} />
                  <div className="flex">
                    <Button variant="ghost" size="icon-lg" aria-label="Edit" onClick={() => setEditing(p)}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="icon-lg" aria-label="Delete" className="text-destructive hover:text-destructive" onClick={() => setDeleting(p)}>
                      <Trash2 />
                    </Button>
                  </div>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      <ProductEditor
        open={editing !== undefined}
        onOpenChange={(v) => !v && setEditing(undefined)}
        meta={meta}
        product={editing ?? null}
        onSaved={() => void load()}
      />
      <Confirm
        open={deleting !== null}
        onOpenChange={(v) => !v && setDeleting(null)}
        title="Delete this product?"
        body={<>“{deleting?.name || label(deleting?.category ?? '')}” and its photos will be deleted. This cannot be undone.</>}
        confirmLabel={busy ? 'Deleting…' : 'Delete'}
        onConfirm={() => void remove()}
        busy={busy}
      />
    </div>
  )
}
