import { AnimatePresence, motion } from 'motion/react'
import { Check, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'

import { TopBar } from '@/components/TopBar'
import { AnimateDigits } from '@/components/ui/animate-digits'
import { Chip } from '@/components/ui/chip'
import {
  ProductCard,
  ProductCardBadge,
  ProductCardContent,
  ProductCardHeader,
  ProductCardImage,
  ProductCardSubtitle,
  ProductCardTitle,
} from '@/components/ui/product-card'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { t, type Lang } from '@/i18n/strings'
import { api, type KioskConfig, type Notice, type Product } from '@/lib/api'
import { cn } from '@/lib/utils'

const PRICE = new Intl.NumberFormat('ru-RU')

/** Catalog tabs (one per slot), product grid, and the outfit tray. */
export function Catalog({
  lang,
  onLang,
  onBack,
  config,
  products,
  section,
  onSection,
  outfit,
  onOutfit,
  onTryOn,
}: {
  lang: Lang
  onLang: (l: Lang) => void
  onBack: () => void
  config: KioskConfig
  products: Product[]
  section: 'men' | 'women'
  onSection: (s: 'men' | 'women') => void
  outfit: string[]
  onOutfit: (ids: string[]) => void
  onTryOn: () => void
}) {
  const visible = useMemo(
    () => products.filter((p) => p.section === section || p.section === 'unisex'),
    [products, section],
  )
  const slots = useMemo(
    () => config.slots.filter((s) => visible.some((p) => p.category === s.id)),
    [config.slots, visible],
  )
  const [tab, setTab] = useState(slots[0]?.id ?? '')
  const [notice, setNotice] = useState<{ text: string; key: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const byId = useMemo(() => new Map(products.map((p) => [p.id, p])), [products])
  const slotLabel = (id: string) => config.slots.find((s) => s.id === id)?.labels[lang] ?? id
  /** Hosted products may have no name: show the category instead. */
  const nameOf = (p: Product) => p.name[lang] || slotLabel(p.category)

  useEffect(() => {
    if (!slots.some((s) => s.id === tab)) setTab(slots[0]?.id ?? '')
  }, [slots, tab])

  useEffect(() => {
    if (!notice) return
    const id = setTimeout(() => setNotice(null), 4000)
    return () => clearTimeout(id)
  }, [notice])

  function noticeText(n: Notice): string {
    const slot = config.slots.find((s) => s.id === n.slot)
    return t(`notice.${n.code === 'unknown_slot' ? 'slot_full' : n.code}`, lang, {
      slot: slotLabel(n.slot),
      max: n.code === 'outfit_full' ? config.max_items : (slot?.max_items ?? 1),
    })
  }

  async function toggle(p: Product) {
    if (busy) return
    setBusy(true)
    try {
      const res = outfit.includes(p.id) ? await api.outfitRemove(outfit, p.id) : await api.outfitAdd(outfit, p.id)
      onOutfit(res.outfit)
      if (res.notices.length) setNotice({ text: noticeText(res.notices[0]), key: Date.now() })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <TopBar lang={lang} onLang={onLang} onBack={onBack} />

      <div className="flex items-end justify-between px-gap-lg pt-gap-lg">
        <div>
          <h1 className="text-title font-semibold">{t('catalog.title', lang)}</h1>
          <p className="mt-2 text-caption text-muted-foreground">{t('catalog.tapHint', lang)}</p>
        </div>
        <SegmentedControl
          aria-label="Section"
          value={section}
          onValueChange={onSection}
          options={[
            { value: 'women' as const, label: t('section.women', lang) },
            { value: 'men' as const, label: t('section.men', lang) },
          ]}
        />
      </div>

      <Tabs value={tab} onValueChange={setTab} className="mt-gap min-h-0 flex-1 px-gap-lg">
        <TabsList>
          {slots.map((s) => {
            const n = outfit.filter((id) => byId.get(id)?.category === s.id).length
            return (
              <TabsTrigger key={s.id} value={s.id}>
                {s.labels[lang]}
                {n > 0 && <span className="flex size-9 items-center justify-center rounded-full bg-accent text-caption text-accent-foreground">{n}</span>}
              </TabsTrigger>
            )
          })}
        </TabsList>
        {slots.map((s) => (
          <TabsContent key={s.id} value={s.id} className="mt-gap min-h-0 flex-1 overflow-y-auto pb-gap">
            <div className="grid grid-cols-2 gap-gap">
              {visible
                .filter((p) => p.category === s.id)
                .map((p) => {
                  const selected = outfit.includes(p.id)
                  return (
                    <ProductCard key={p.id} selected={selected} onClick={() => toggle(p)}>
                      <ProductCardImage src={p.image_url} alt={nameOf(p)}>
                        {selected && (
                          <ProductCardBadge>
                            <Check className="size-6" />
                            {t('catalog.added', lang)}
                          </ProductCardBadge>
                        )}
                      </ProductCardImage>
                      <ProductCardContent>
                        <ProductCardHeader>
                          <ProductCardTitle>{nameOf(p)}</ProductCardTitle>
                          {p.price != null && (
                            <ProductCardSubtitle>
                              {PRICE.format(p.price)} {t('price.currency', lang)}
                            </ProductCardSubtitle>
                          )}
                        </ProductCardHeader>
                      </ProductCardContent>
                    </ProductCard>
                  )
                })}
            </div>
          </TabsContent>
        ))}
      </Tabs>

      {/* Outfit tray */}
      <div className="relative shrink-0 rounded-t-3xl border-t bg-card px-gap-lg pb-gap-lg pt-gap shadow-[0_-12px_40px_-20px_rgb(0_0_0/0.25)]">
        <AnimatePresence>
          {notice && (
            <motion.div
              key={notice.key}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 12 }}
              className="absolute inset-x-gap-lg -top-gap-sm -translate-y-full rounded-2xl bg-foreground px-gap py-gap-sm text-body text-background shadow-lg"
              role="status"
            >
              {notice.text}
            </motion.div>
          )}
        </AnimatePresence>

        <div className="flex items-center justify-between">
          <h2 className="text-lead font-semibold">{t('tray.title', lang)}</h2>
          <div className="flex items-center gap-2 text-body text-muted-foreground">
            <AnimateDigits value={String(outfit.length)} enterDamping={22} enterBlur={12} className="font-semibold text-foreground" />
            <span>/ {config.max_items}</span>
          </div>
        </div>

        <div className="mt-gap-sm flex min-h-touch flex-wrap gap-gap-sm">
          {outfit.length === 0 ? (
            <p className="flex h-touch items-center text-body text-muted-foreground">{t('tray.empty', lang)}</p>
          ) : (
            outfit.map((id) => {
              const p = byId.get(id)
              if (!p) return null
              return (
                <Chip key={id} variant="outline" dismissible dismissLabel={t('tray.remove', lang)} onDismiss={() => toggle(p)} className="max-w-[460px]">
                  {nameOf(p)}
                </Chip>
              )
            })
          )}
        </div>

        <button
          type="button"
          disabled={outfit.length === 0}
          onClick={onTryOn}
          className={cn(
            'mt-gap flex h-touch-lg w-full items-center justify-center gap-gap-sm rounded-full text-lead font-semibold transition-transform active:scale-[0.98]',
            outfit.length ? 'bg-accent text-accent-foreground' : 'bg-muted text-muted-foreground',
          )}
        >
          <Sparkles className="size-9" />
          {t('catalog.tryOn', lang)}
        </button>
      </div>
    </div>
  )
}
