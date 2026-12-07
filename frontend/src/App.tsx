/**
 * Kiosk flow (Milestone 2, MockEngine unless the backend was started with --real):
 * attract -> catalog + tray (Women/Men switch in the catalog) -> camera (outline, 3-2-1) -> generating -> result + QR.
 * Any screen except attract and generating returns to attract after `idle_reset_s` without a touch.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'

import { KioskFrame } from '@/components/KioskFrame'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useIdleReset } from '@/hooks/useIdleReset'
import { t, type Lang } from '@/i18n/strings'
import { ApiError, api, type GenerateResult, type KioskConfig, type Product } from '@/lib/api'
import { needFor } from '@/lib/framing'
import { warmUpPose } from '@/lib/pose'
import { Attract } from '@/screens/Attract'
import { Camera } from '@/screens/Camera'
import { Catalog } from '@/screens/Catalog'
import { ErrorScreen } from '@/screens/ErrorScreen'
import { Generating } from '@/screens/Generating'
import { Result } from '@/screens/Result'
import { Settings } from '@/screens/Settings'

const MAIN_CLOTHES = ['top', 'outerwear', 'bottom', 'one_piece']

type Step = 'settings' | 'attract' | 'catalog' | 'camera' | 'generating' | 'result' | 'error'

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

  useEffect(() => {
    Promise.all([api.config(), api.catalog()])
      .then(([c, cat]) => {
        setConfig(c)
        setLang(c.default_language)
        setProducts(cat.products)
      })
      .catch(() => setLoadError(true))
  }, [])

  const photoUrl = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo])
  useEffect(() => () => {
    if (photoUrl) URL.revokeObjectURL(photoUrl)
  }, [photoUrl])

  const reset = useCallback(() => {
    setStep('attract')
    setSection('women')
    setOutfit([])
    setPhoto(null)
    setResult(null)
    setLimitReached(false)
    if (config) setLang(config.default_language)
  }, [config])

  const idle = useIdleReset(step !== 'attract' && step !== 'generating' && step !== 'settings', config?.idle_reset_s ?? 60, reset)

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
