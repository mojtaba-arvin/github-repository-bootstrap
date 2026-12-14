import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Download,
  LoaderCircle,
  Pause,
  Play,
  X,
} from 'lucide-react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import {
  UNIT,
  drawFrame,
  ensureFonts,
  locate,
  paperColor,
} from '@/lib/diagram/render'
import { useTheme } from '@/lib/theme'
import { scenes } from '@/lib/diagram/scenes'
import { download, exportGif } from '@/lib/diagram/gif'

const sceneStart = (i: number) =>
  scenes.slice(0, i).reduce((s, x) => s + x.duration, 0)
const loopLength = sceneStart(scenes.length)

type Scope = 'all' | 'scene'
const SIZES = [
  { px: 600, label: '600px' },
  { px: 800, label: '800px' },
]

export function DiagramPlayer() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const timeRef = useRef(0)
  const playingRef = useRef(true)
  const [playing, setPlaying] = useState(true)
  const [active, setActive] = useState(0)

  const [scope, setScope] = useState<Scope>('all')
  const [size, setSize] = useState(600)
  const [progress, setProgress] = useState<number | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const { theme } = useTheme()
  const themeRef = useRef(theme)
  useEffect(() => {
    themeRef.current = theme
  }, [theme])

  // render loop
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      playingRef.current = false
      requestAnimationFrame(() => setPlaying(false))
      timeRef.current = scenes[0].duration - 0.4
    }

    let raf = 0
    let last = performance.now()
    let ready = false
    ensureFonts().then(() => (ready = true))

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const w = canvas.clientWidth
      canvas.width = Math.round(w * dpr)
      canvas.height = Math.round(w * dpr)
    }
    resize()
    const ro = new ResizeObserver(resize)
    ro.observe(canvas)

    const frame = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.1)
      last = now
      if (playingRef.current && ready) {
        timeRef.current = (timeRef.current + dt) % loopLength
      }
      const { index, t } = locate(timeRef.current)
      setActive((a) => (a === index ? a : index))
      const s = canvas.width / UNIT
      ctx.setTransform(s, 0, 0, s, 0, 0)
      drawFrame(ctx, index, t, themeRef.current)
      raf = requestAnimationFrame(frame)
    }
    raf = requestAnimationFrame(frame)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
    }
  }, [])

  const togglePlay = useCallback(() => {
    playingRef.current = !playingRef.current
    setPlaying(playingRef.current)
  }, [])

  const goTo = useCallback((i: number) => {
    const n = (i + scenes.length) % scenes.length
    timeRef.current = sceneStart(n)
    // when paused, show the finished state of the scene instead of a blank fade-in
    if (!playingRef.current) timeRef.current += scenes[n].duration - 0.4
    setActive(n)
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null
      if (el && ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(el.tagName))
        return
      if (e.key === 'ArrowRight') goTo(locate(timeRef.current).index + 1)
      else if (e.key === 'ArrowLeft') goTo(locate(timeRef.current).index - 1)
      else if (e.key === ' ') {
        e.preventDefault()
        togglePlay()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [goTo, togglePlay])

  const runExport = async () => {
    const controller = new AbortController()
    abortRef.current = controller
    setProgress(0)
    try {
      const indexes = scope === 'all' ? scenes.map((_, i) => i) : [active]
      const blob = await exportGif({
        size,
        fps: 12,
        sceneIndexes: indexes,
        theme,
        onProgress: setProgress,
        signal: controller.signal,
      })
      const name =
        scope === 'all'
          ? `repository-bootstrap-${size}.gif`
          : `repository-bootstrap-${String(active + 1).padStart(2, '0')}-${scenes[active].id}-${size}.gif`
      download(blob, name)
      toast.success('GIF ready', {
        description: `${name} · ${(blob.size / 1024 / 1024).toFixed(1)} MB`,
      })
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        toast.error('Export failed', { description: (err as Error).message })
      }
    } finally {
      abortRef.current = null
      setProgress(null)
    }
  }

  const exporting = progress !== null

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)] lg:gap-12">
      {/* stage */}
      <div>
        <div
          className="relative overflow-hidden rounded-xl border shadow-[0_1px_0_rgba(0,0,0,0.04),0_24px_48px_-24px_rgba(0,0,0,0.18)] dark:shadow-[0_24px_48px_-24px_rgba(0,0,0,0.6)]"
          style={{ backgroundColor: paperColor(theme) }}
        >
          <canvas
            ref={canvasRef}
            className="block aspect-square w-full"
            role="img"
            aria-label={`Diagram, scene ${active + 1} of ${scenes.length}: ${scenes[active].headline}`}
          />
        </div>

        {/* transport */}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1">
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => goTo(active - 1)}
              aria-label="Previous scene"
            >
              <ChevronLeft />
            </Button>
            <Button
              variant="outline"
              size="icon-sm"
              onClick={togglePlay}
              aria-label={playing ? 'Pause' : 'Play'}
            >
              {playing ? <Pause /> : <Play />}
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={() => goTo(active + 1)}
              aria-label="Next scene"
            >
              <ChevronRight />
            </Button>
          </div>
          <div
            className="flex items-center gap-1.5"
            role="tablist"
            aria-label="Scenes"
          >
            {scenes.map((s, i) => (
              <button
                key={s.id}
                role="tab"
                aria-selected={i === active}
                aria-label={`Scene ${i + 1}`}
                onClick={() => goTo(i)}
                className={cn(
                  'h-1.5 rounded-full transition-all',
                  i === active
                    ? 'w-8 bg-foreground'
                    : 'w-4 bg-border hover:bg-muted-foreground',
                )}
              />
            ))}
          </div>
          <span className="ml-auto font-mono text-xs text-muted-foreground">
            ← → to step · space to pause
          </span>
        </div>

        {/* export */}
        <div className="mt-6 rounded-xl border bg-card p-4">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <div className="font-mono text-xs uppercase tracking-wider text-muted-foreground">
              Export for social
            </div>
            <Segmented
              label="Scope"
              value={scope}
              onChange={(v) => setScope(v as Scope)}
              disabled={exporting}
              options={[
                { value: 'all', label: 'Full thread' },
                { value: 'scene', label: `Scene ${active + 1}` },
              ]}
            />
            <Segmented
              label="Size"
              value={String(size)}
              onChange={(v) => setSize(Number(v))}
              disabled={exporting}
              options={SIZES.map((s) => ({
                value: String(s.px),
                label: s.label,
              }))}
            />
            <div className="ml-auto flex items-center gap-2">
              {exporting && (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => abortRef.current?.abort()}
                  aria-label="Cancel export"
                >
                  <X />
                </Button>
              )}
              <Button
                onClick={runExport}
                disabled={exporting}
                className="min-w-36"
              >
                {exporting ? (
                  <>
                    <LoaderCircle className="animate-spin" />
                    {Math.round((progress ?? 0) * 100)}%
                  </>
                ) : (
                  <>
                    <Download />
                    Export GIF
                  </>
                )}
              </Button>
            </div>
          </div>
          {exporting && (
            <div className="mt-3 h-1 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full bg-primary transition-[width]"
                style={{ width: `${(progress ?? 0) * 100}%` }}
              />
            </div>
          )}
        </div>
      </div>

      {/* thread */}
      <ol className="flex flex-col gap-1">
        {scenes.map((s, i) => (
          <li key={s.id}>
            <button
              onClick={() => goTo(i)}
              className={cn(
                'group w-full rounded-lg border border-transparent px-4 py-3 text-left transition-colors',
                i === active ? 'border-border bg-card' : 'hover:bg-muted/60',
              )}
              aria-current={i === active ? 'step' : undefined}
            >
              <div className="flex items-baseline gap-3">
                <span
                  className={cn(
                    'font-mono text-xs',
                    i === active ? 'text-brand' : 'text-muted-foreground',
                  )}
                >
                  {i + 1}/
                </span>
                <span
                  className={cn(
                    'font-medium',
                    i !== active &&
                      'text-muted-foreground group-hover:text-foreground',
                  )}
                >
                  {s.kicker}
                </span>
              </div>
              <div
                className={cn(
                  'grid transition-[grid-template-rows] duration-300',
                  i === active ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]',
                )}
              >
                <div className="overflow-hidden">
                  <div className="space-y-2 pt-2 pl-7 text-sm leading-relaxed text-muted-foreground">
                    {s.post.map((p, j) => (
                      <p key={j} className="whitespace-pre-line">
                        {p}
                      </p>
                    ))}
                  </div>
                </div>
              </div>
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
}

function Segmented({
  label,
  value,
  options,
  onChange,
  disabled,
}: {
  label: string
  value: string
  options: { value: string; label: string }[]
  onChange: (v: string) => void
  disabled?: boolean
}) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="inline-flex rounded-md border bg-background p-0.5"
    >
      {options.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={value === o.value}
          disabled={disabled}
          onClick={() => onChange(o.value)}
          className={cn(
            'rounded px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-50',
            value === o.value
              ? 'bg-foreground text-background'
              : 'text-muted-foreground hover:text-foreground',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}
