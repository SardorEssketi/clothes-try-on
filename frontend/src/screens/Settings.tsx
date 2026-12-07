/**
 * Hidden settings screen (staff): hold the top-left corner of the start screen for 3 s.
 * Camera device, rotation (sideways webcams), mirror, debug overlay, and a field-of-view tool.
 * Saved on this machine only (backend: data/kiosk_local.json; only the kiosk itself may save).
 */
import { Check, Minus, Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { CameraView, type CameraViewHandle } from '@/components/CameraView'
import { TopBar } from '@/components/TopBar'
import { SegmentedControl } from '@/components/ui/segmented-control'
import { t, type Lang } from '@/i18n/strings'
import { api, type KioskConfig } from '@/lib/api'
import { listCameras, type CameraSettings, type Rotation } from '@/lib/camera'
import { cropSize, headTop, verticalFovDeg, type Point } from '@/lib/framing'
import { cn } from '@/lib/utils'

const FULL_BODY_M = 1.8
/** Head/feet room in the photo for a full-body shot (photo height = person height x this). */
const ROOM = 1.12

export function Settings({
  lang,
  onLang,
  config,
  onDone,
}: {
  lang: Lang
  onLang: (l: Lang) => void
  config: KioskConfig
  onDone: (saved?: Pick<KioskConfig, 'camera' | 'framing' | 'ad_mode'>) => void
}) {
  const view = useRef<CameraViewHandle>(null)
  const [camera, setCamera] = useState<CameraSettings>(config.camera)
  const [debug, setDebug] = useState(config.framing.debug_overlay)
  const [adMode, setAdMode] = useState(!!config.ad_mode)
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [opened, setOpened] = useState<{ label: string; deviceId: string; width: number; height: number } | null>(null)
  const [status, setStatus] = useState<'idle' | 'saved' | 'failed'>('idle')
  const [heightCm, setHeightCm] = useState(175)
  const [distCm, setDistCm] = useState(250)
  const [fov, setFov] = useState<{ deg: number; dist: number } | null>(null)

  useEffect(() => {
    if (opened) listCameras().then(setDevices).catch(() => setDevices([]))
  }, [opened])

  // Field of view from the person in view: how much of the frame height they fill.
  useEffect(() => {
    const samples: number[] = []
    const id = setInterval(() => {
      const poses = view.current?.poses() ?? []
      if (poses.length !== 1 || !opened) return setFov(null)
      const lm: Point[] = poses[0]
      const feet = [29, 30, 31, 32].map((i) => lm[i]).filter((p) => (p.visibility ?? 0) >= 0.5)
      const top = headTop(lm)
      const bottom = Math.max(...feet.map((p) => p.y))
      if (feet.length < 2 || top.y < 0 || bottom > 1) return setFov(null)
      samples.push(verticalFovDeg(heightCm / 100, distCm / 100, bottom - top.y))
      if (samples.length > 15) samples.shift()
      const deg = [...samples].sort((a, b) => a - b)[Math.floor(samples.length / 2)] // median: steady
      // Distance where a 1.80 m person (+ room) fills the photo height (the 2:3 crop of the frame).
      const sideways = camera.rotation !== 0
      const fw = sideways ? opened.height : opened.width
      const fh = sideways ? opened.width : opened.height
      const cropH = cropSize(fw, fh).h
      const tanHalf = Math.tan((deg * Math.PI) / 360) * cropH
      setFov({ deg, dist: (FULL_BODY_M * ROOM) / (2 * tanHalf) })
    }, 300)
    return () => clearInterval(id)
  }, [heightCm, distCm, opened, camera.rotation])

  async function save() {
    try {
      const saved = await api.saveLocal({
        camera: { ...camera, device_id: opened?.deviceId ?? camera.device_id, device_label: opened?.label ?? camera.device_label },
        framing: { debug_overlay: debug },
        ads: { enabled: adMode },
      })
      setStatus('saved')
      setTimeout(() => onDone(saved), 600)
    } catch {
      setStatus('failed')
    }
  }

  const onOff = [
    { value: 'on' as const, label: t('settings.on', lang) },
    { value: 'off' as const, label: t('settings.off', lang) },
  ]
  const sideways = camera.rotation !== 0
  const picture = opened ? { w: sideways ? opened.height : opened.width, h: sideways ? opened.width : opened.height } : null

  return (
    <div className="flex h-full flex-col">
      <TopBar lang={lang} onLang={onLang} onBack={() => onDone()} />
      <h1 className="px-gap-lg pt-gap text-title font-semibold">{t('settings.title', lang)}</h1>

      <div className="mt-gap flex min-h-0 flex-1 gap-gap px-gap-lg">
        <CameraView
          ref={view}
          camera={camera}
          limits={config.framing}
          need="feet"
          debug={debug}
          className="aspect-[2/3] h-[690px] shrink-0 rounded-3xl"
          onOpened={setOpened}
        />

        <div className="flex min-w-0 flex-1 flex-col gap-gap overflow-y-auto">
          <Field label={t('settings.camera', lang)}>
            <div className="flex flex-col gap-gap-sm">
              {devices.map((d, i) => {
                const on = d.deviceId === opened?.deviceId
                return (
                  <button
                    key={d.deviceId || i}
                    type="button"
                    onClick={() => setCamera((c) => ({ ...c, device_id: d.deviceId, device_label: d.label }))}
                    className={cn(
                      'flex min-h-touch items-center gap-gap-sm rounded-2xl px-gap text-left text-caption',
                      on ? 'bg-foreground text-background' : 'bg-secondary',
                    )}
                  >
                    {on && <Check className="size-7 shrink-0" />}
                    <span className="truncate">{d.label || `Camera ${i + 1}`}</span>
                  </button>
                )
              })}
            </div>
            {picture && <p className="mt-2 text-caption text-muted-foreground">{t('settings.resolution', lang, picture)}</p>}
          </Field>

          <Field label={t('settings.rotation', lang)}>
            <SegmentedControl
              aria-label={t('settings.rotation', lang)}
              value={String(camera.rotation) as '0' | '90' | '270'}
              onValueChange={(v) => setCamera((c) => ({ ...c, rotation: Number(v) as Rotation }))}
              options={(['0', '90', '270'] as const).map((v) => ({ value: v, label: `${v}°` }))}
            />
          </Field>

          <Field label={t('settings.mirror', lang)}>
            <SegmentedControl
              aria-label={t('settings.mirror', lang)}
              value={camera.mirror ? 'on' : 'off'}
              onValueChange={(v) => setCamera((c) => ({ ...c, mirror: v === 'on' }))}
              options={onOff}
            />
          </Field>

          {!config.hosted && (
            <Field label={t('settings.adMode', lang)}>
              <SegmentedControl aria-label={t('settings.adMode', lang)} value={adMode ? 'on' : 'off'} onValueChange={(v) => setAdMode(v === 'on')} options={onOff} />
            </Field>
          )}
          <Field label={t('settings.debug', lang)}>
            <SegmentedControl aria-label={t('settings.debug', lang)} value={debug ? 'on' : 'off'} onValueChange={(v) => setDebug(v === 'on')} options={onOff} />
          </Field>
        </div>
      </div>

      <section className="mx-gap-lg mt-gap rounded-3xl bg-card p-gap shadow-sm">
        <h2 className="text-lead font-semibold">{t('settings.fov', lang)}</h2>
        <p className="mt-2 text-caption text-muted-foreground">{t('settings.fovHow', lang)}</p>
        <div className="mt-gap flex gap-gap">
          <Stepper label={t('settings.height', lang)} value={heightCm} step={1} min={120} max={220} unit="cm" onChange={setHeightCm} />
          <Stepper label={t('settings.distance', lang)} value={distCm} step={10} min={50} max={800} unit="cm" onChange={setDistCm} />
        </div>
        <p className="mt-gap text-body font-medium" aria-live="polite">
          {fov
            ? t('settings.fovResult', lang, { deg: fov.deg.toFixed(1), d: fov.dist.toFixed(2) })
            : t('settings.fovWaiting', lang)}
        </p>
      </section>

      <div className="flex gap-gap px-gap-lg py-gap-lg">
        <button
          type="button"
          onClick={save}
          className="flex h-touch-lg flex-1 items-center justify-center gap-gap-sm rounded-full bg-accent text-lead font-semibold text-accent-foreground active:scale-[0.98]"
        >
          {status === 'saved' ? t('settings.saved', lang) : status === 'failed' ? t('settings.saveFailed', lang) : t('settings.save', lang)}
        </button>
      </div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-gap-sm">
      <span className="text-caption font-medium text-muted-foreground">{label}</span>
      {children}
    </div>
  )
}

function Stepper({
  label,
  value,
  step,
  min,
  max,
  unit,
  onChange,
}: {
  label: string
  value: number
  step: number
  min: number
  max: number
  unit: string
  onChange: (v: number) => void
}) {
  const btn = 'flex size-touch items-center justify-center rounded-full bg-secondary active:scale-95 disabled:opacity-40'
  return (
    <div className="flex flex-1 flex-col gap-gap-sm">
      <span className="text-caption text-muted-foreground">{label}</span>
      <div className="flex items-center gap-gap-sm">
        <button type="button" className={btn} disabled={value <= min} onClick={() => onChange(Math.max(min, value - step))} aria-label={`${label} -`}>
          <Minus className="size-8" />
        </button>
        <span className="min-w-[4.5em] text-center text-lead font-semibold tabular-nums">
          {value} {unit}
        </span>
        <button type="button" className={btn} disabled={value >= max} onClick={() => onChange(Math.min(max, value + step))} aria-label={`${label} +`}>
          <Plus className="size-8" />
        </button>
      </div>
    </div>
  )
}
