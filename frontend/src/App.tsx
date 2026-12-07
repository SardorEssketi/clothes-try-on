/**
 * Kiosk flow (Milestone 2, MockEngine unless the backend was started with --real):
 * attract -> catalog + tray (Women/Men switch in the catalog) -> camera (outline, 3-2-1) -> generating -> result + QR.
 * Any screen except attract and generating returns to attract after `idle_reset_s` without a touch.
 *
 * Hosted (Vercel) adds ad mode: the ads play while nobody is in front (step 'ads'); standing close
 * or a touch wakes the kiosk; with nobody seen and no touch for PRESENCE.awayS seconds it goes back
 * to the ads (never while a photo is being made), forgetting the outfit, the result and its QR.
 * There the touch timer is used only if the camera or the pose model is unavailable.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { KioskFrame } from '@/components/KioskFrame'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useIdleReset } from '@/hooks/useIdleReset'
import { usePresence } from '@/hooks/usePresence'
import { t, type Lang } from '@/i18n/strings'
import { ApiError, api, playlist, type AdItem, type GenerateResult, type KioskConfig, type Product } from '@/lib/api'
import { needFor } from '@/lib/framing'
import { warmUpPose } from '@/lib/pose'
import { PRESENCE_DEBUG } from '@/lib/presence'
import { Ads } from '@/screens/Ads'
import { Attract } from '@/screens/Attract'
import { Camera } from '@/screens/Camera'
import { Catalog } from '@/screens/Catalog'
import { ErrorScreen } from '@/screens/ErrorScreen'
import { Generating } from '@/screens/Generating'
import { Result } from '@/screens/Result'
import { Settings } from '@/screens/Settings'

const MAIN_CLOTHES = ['top', 'outerwear', 'bottom', 'one_piece']
/** Hosted: how often the screen fetches its settings, products and ads playlist. */
const REFRESH_MS = 60000

type Step = 'ads' | 'settings' | 'attract' | 'catalog' | 'camera' | 'generating' | 'result' | 'error'

export default function App() {
  const [config, setConfig] = useState<KioskConfig | null>(null)
  const [products, setProducts] = useState<Product[]>([])
  const [loadError, setLoadError] = useState(false)
  // The pose model's first run freezes the page for seconds: do it now, behind "Getting ready",
  // not when a visitor opens the camera.
  const [warm, setWarm] = useState(false)
  useEffect(() => {
    const giveUp = setTimeout(() => setWarm(true), 20000)
    warmUpPose().finally(() => {
      clearTimeout(giveUp)
      setWarm(true)
    })
    return () => clearTimeout(giveUp)
  }, [])

  const [step, setStep] = useState<Step>('attract')
  const [lang, setLang] = useState<Lang>('uz')
  const [section, setSection] = useState<'men' | 'women'>('women')
  const [outfit, setOutfit] = useState<string[]>([])
  const [photo, setPhoto] = useState<Blob | null>(null)
  const [result, setResult] = useState<GenerateResult | null>(null)
  const [limitReached, setLimitReached] = useState(false)
  const [genDone, setGenDone] = useState(false)
  const [ads, setAds] = useState<AdItem[]>([])
  const stepRef = useRef(step)
  stepRef.current = step

  const loadAds = useCallback(
    () =>
      playlist()
        .then((p) => setAds((old) => (JSON.stringify(old) === JSON.stringify(p.items) ? old : p.items)))
        .catch(() => undefined), // keep playing what we have
    [],
  )

  useEffect(() => {
    Promise.all([api.config(), api.catalog()])
      .then(([c, cat]) => {
        setConfig(c)
        setLang(c.default_language)
        setProducts(cat.products)
        if (c.hosted ? !!c.device : !!c.ad_mode) setStep('ads')
      })
      .catch(() => setLoadError(true))
  }, [loadAds])

  // Hosted: every registered screen. PC: when switched on in the settings screen.
  const adMode = config?.hosted ? !!config.device : !!config?.ad_mode
  useEffect(() => {
    if (adMode) void loadAds()
    else if (stepRef.current === 'ads') setStep('attract') // switched off in the settings
  }, [adMode, loadAds])

  // Hosted: fetch settings, products and the playlist about once a minute. New settings and
  // products wait until nobody is using the screen, so a visitor's choices never change under them.
  const pending = useRef<{ config: KioskConfig; products: Product[] } | null>(null)
  useEffect(() => {
    if (!adMode) return
    const id = setInterval(() => {
      void loadAds()
      Promise.all([api.config(), api.catalog()])
        .then(([c, cat]) => {
          if (stepRef.current === 'ads') {
            setConfig(c)
            setProducts(cat.products)
          } else pending.current = { config: c, products: cat.products }
        })
        .catch(() => undefined)
    }, REFRESH_MS)
    return () => clearInterval(id)
  }, [adMode, loadAds])

  const photoUrl = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo])
  useEffect(() => () => {
    if (photoUrl) URL.revokeObjectURL(photoUrl)
  }, [photoUrl])

  const reset = useCallback(() => {
    setStep(adMode ? 'ads' : 'attract')
    setSection('women')
    setOutfit([])
    setPhoto(null)
    setResult(null)
    setLimitReached(false)
    const fresh = pending.current
    pending.current = null
    if (fresh) {
      setConfig(fresh.config)
      setProducts(fresh.products)
    }
    const c = fresh?.config ?? config
    if (c) setLang(c.default_language)
  }, [config, adMode])

  const presence = usePresence({
    enabled: adMode,
    camera: config?.camera,
    mode: step === 'ads' ? 'ads' : 'active',
    hold: step === 'generating' || step === 'settings',
    onWake: () => stepRef.current === 'ads' && setStep('attract'),
    onAway: reset,
  })

  // The touch timer: on the PC as before; hosted only when presence detection cannot run.
  const idle = useIdleReset(
    adMode
      ? presence.status === 'unavailable' && step !== 'ads' && step !== 'generating' && step !== 'settings'
      : step !== 'attract' && step !== 'generating' && step !== 'settings',
    config?.idle_reset_s ?? 60,
    reset,
  )

  async function generate(p: Blob) {
    setPhoto(p)
    setGenDone(false)
    setStep('generating')
    try {
      const res = await api.generate(p, outfit)
      setGenDone(true) // let the bar reach 100% before the result appears
      await new Promise((r) => setTimeout(r, 500))
      setResult(res)
      setPhoto(null) // the captured photo is not kept in the browser either
      setStep('result')
    } catch (e) {
      setLimitReached(e instanceof ApiError && e.status === 429)
      setStep('error')
    }
  }

  // Start screen: clothes only (user decision 2026-12-05): no shoes, bags, hats, glasses or accessories.
  const marquee = useMemo(() => {
    // Take turns across the categories so the row mixes tops, jackets, trousers and dresses.
    const groups = MAIN_CLOTHES.map((c) => products.filter((p) => p.category === c))
    const mixed: string[] = []
    for (let i = 0; mixed.length < 14 && groups.some((g) => i < g.length); i++)
      for (const g of groups) if (i < g.length && mixed.length < 14) mixed.push(g[i].image_url)
    return mixed
  }, [products])

  if (loadError) {
    return (
      <KioskFrame>
        <div className="flex h-full flex-col items-center justify-center gap-gap p-gap-xl text-center">
          <h1 className="text-title font-semibold">{t('error.title', lang)}</h1>
          <p className="text-body text-muted-foreground">Backend not reachable on :8000</p>
        </div>
      </KioskFrame>
    )
  }
  // Hosted: without a valid device key every photo would be refused (401), so say it now, not
  // after the visitor has chosen an outfit and posed.
  if (config?.hosted && !config.device) {
    return (
      <KioskFrame>
        <div className="flex h-full flex-col items-center justify-center gap-gap p-gap-xl text-center">
          <h1 className="text-title font-semibold">{t('setup.title', lang)}</h1>
          <p className="text-lead text-muted-foreground">{t('setup.body', lang)}</p>
        </div>
      </KioskFrame>
    )
  }
  if (!config || !warm) {
    return (
      <KioskFrame>
        <div className="flex h-full items-center justify-center">
          <p className="text-lead font-medium text-muted-foreground">{t('app.starting', lang)}</p>
        </div>
      </KioskFrame>
    )
  }

  const common = { lang, onLang: setLang }

  return (
    <KioskFrame>
      {step === 'ads' && <Ads items={ads} lang={lang} onWake={() => setStep('attract')} />}
      {adMode && PRESENCE_DEBUG && step !== 'camera' && (
        <canvas ref={presence.debugCanvas} aria-hidden className="pointer-events-none absolute bottom-6 left-6 z-50 w-[320px] rounded-2xl shadow-xl" />
      )}
      {step === 'attract' && <Attract {...common} images={marquee} onStart={() => setStep('catalog')} onSettings={() => setStep('settings')} />}
      {step === 'settings' && (
        <Settings
          {...common}
          config={config}
          onDone={(saved) => {
            if (saved) setConfig({ ...config, ...saved })
            setStep('attract')
          }}
        />
      )}
      {step === 'catalog' && (
        <Catalog
          {...common}
          onBack={reset}
          config={config}
          products={products}
          section={section}
          onSection={setSection}
          outfit={outfit}
          onOutfit={setOutfit}
          onTryOn={() => setStep('camera')}
        />
      )}
      {step === 'camera' && (
        <Camera
          {...common}
          onBack={() => setStep('catalog')}
          config={config}
          need={needFor(outfit.map((id) => products.find((p) => p.id === id)?.category ?? ''))}
          allowTestPhoto={config.engine === 'mock'}
          onCaptured={generate}
        />
      )}
      {step === 'generating' && <Generating lang={lang} photoUrl={photoUrl} expectedS={config.expected_generation_s} done={genDone} />}
      {step === 'result' && result && (
        <Result {...common} result={result} onAnother={() => setStep('catalog')} onFinish={reset} />
      )}
      {step === 'error' && (
        <ErrorScreen
          {...common}
          limitReached={limitReached}
          onRetry={() => (photo ? generate(photo) : setStep('camera'))}
          onBack={() => setStep('catalog')}
        />
      )}

      <Dialog open={idle.warning !== null} onOpenChange={(o) => !o && idle.dismiss()}>
        <DialogContent container={document.getElementById('kiosk-canvas')} hideClose>
          <DialogHeader>
            <DialogTitle>{t('idle.title', lang)}</DialogTitle>
            <DialogDescription className="text-lead">{t('idle.body', lang, { s: idle.warning ?? 0 })}</DialogDescription>
          </DialogHeader>
          <DialogFooter className="mt-gap">
            <Button className="h-touch-lg flex-1 rounded-full bg-accent text-lead text-accent-foreground active:scale-95" onClick={idle.dismiss}>
              {t('idle.continue', lang)}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </KioskFrame>
  )
}
