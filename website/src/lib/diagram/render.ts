import { scenes } from './scenes'

/**
 * Canvas renderer for the five-scene diagram. Everything is drawn in a
 * 1000 x 1000 unit space; callers scale the context to the real size.
 * The same function powers the on-page player and the GIF export, so
 * what you see is exactly what you download.
 */

export const UNIT = 1000

export type DiagramTheme = 'light' | 'dark'

const PALETTES = {
  light: {
    paper: '#F4F3EE',
    panel: '#FBFAF7',
    sheet: '#FFFFFF',
    ink: '#17171B',
    muted: '#8B8A85',
    line: '#D6D4CC',
    accent: '#178A4C',
    accentSoft: '#DCEFE3',
    danger: '#D4472F',
    dangerSoft: '#F7DDD6',
    /** secondary text on solid ink boxes */
    onInkMuted: '#B9B8B2',
    onInkAccent: '#7FD3A2',
  },
  dark: {
    paper: '#121214',
    panel: '#1A1A1D',
    sheet: '#222226',
    ink: '#ECEBE6',
    muted: '#8B8A85',
    line: '#34343A',
    accent: '#3DBE78',
    accentSoft: '#173524',
    danger: '#F0644A',
    dangerSoft: '#3A1D18',
    onInkMuted: '#5C5B57',
    onInkAccent: '#178A4C',
  },
} as const

type PaletteKey = keyof typeof PALETTES.light
type DiagramPalette = Record<PaletteKey, string>

/** Active palette. Mirrors the CSS theme; swapped by `drawFrame`. */
export const C: DiagramPalette = { ...PALETTES.dark }

/** Canvas background for a theme, for the element behind the canvas. */
export const paperColor = (theme: DiagramTheme) => PALETTES[theme].paper

const SANS = 'Inter, system-ui, -apple-system, Segoe UI, sans-serif'
const MONO = '"JetBrains Mono", ui-monospace, Menlo, Consolas, monospace'

type Ctx = CanvasRenderingContext2D

// ── easing / timing ────────────────────────────────────────────────
const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x))
const easeOut = (x: number) => 1 - Math.pow(1 - clamp(x), 3)
const easeInOut = (x: number) => {
  const v = clamp(x)
  return v < 0.5 ? 4 * v * v * v : 1 - Math.pow(-2 * v + 2, 3) / 2
}
/** 0→1 progress of a step that starts at `start` and lasts `dur` seconds. */
const at = (t: number, start: number, dur = 0.5) => easeOut((t - start) / dur)
const lerp = (a: number, b: number, k: number) => a + (b - a) * k

// ── primitives ─────────────────────────────────────────────────────
function font(ctx: Ctx, size: number, weight = 400, mono = false) {
  ctx.font = `${weight} ${size}px ${mono ? MONO : SANS}`
}

function text(
  ctx: Ctx,
  str: string,
  x: number,
  y: number,
  o: {
    size?: number
    weight?: number
    mono?: boolean
    color?: string
    align?: CanvasTextAlign
    alpha?: number
  } = {},
) {
  ctx.save()
  font(ctx, o.size ?? 20, o.weight ?? 400, o.mono ?? false)
  ctx.fillStyle = o.color ?? C.ink
  ctx.textAlign = o.align ?? 'left'
  ctx.textBaseline = 'middle'
  ctx.globalAlpha *= o.alpha ?? 1
  ctx.fillText(str, x, y)
  ctx.restore()
}

function wrap(ctx: Ctx, str: string, maxW: number) {
  const words = str.split(' ')
  const lines: string[] = []
  let line = ''
  for (const w of words) {
    const next = line ? `${line} ${w}` : w
    if (ctx.measureText(next).width > maxW && line) {
      lines.push(line)
      line = w
    } else line = next
  }
  if (line) lines.push(line)
  return lines
}

function rrect(ctx: Ctx, x: number, y: number, w: number, h: number, r = 14) {
  ctx.beginPath()
  ctx.roundRect(x, y, w, h, r)
}

function box(
  ctx: Ctx,
  x: number,
  y: number,
  w: number,
  h: number,
  o: {
    fill?: string
    stroke?: string
    dash?: number[]
    alpha?: number
    r?: number
    lw?: number
  } = {},
) {
  ctx.save()
  ctx.globalAlpha *= o.alpha ?? 1
  rrect(ctx, x, y, w, h, o.r ?? 14)
  if (o.fill) {
    ctx.fillStyle = o.fill
    ctx.fill()
  }
  if (o.stroke) {
    ctx.setLineDash(o.dash ?? [])
    ctx.strokeStyle = o.stroke
    ctx.lineWidth = o.lw ?? 2
    ctx.stroke()
  }
  ctx.restore()
}

function arrow(
  ctx: Ctx,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  o: {
    progress?: number
    color?: string
    dash?: number[]
    flow?: number
    lw?: number
    head?: boolean
  } = {},
) {
  const p = clamp(o.progress ?? 1)
  if (p <= 0) return
  const ex = lerp(x1, x2, p)
  const ey = lerp(y1, y2, p)
  ctx.save()
  ctx.strokeStyle = o.color ?? C.ink
  ctx.fillStyle = o.color ?? C.ink
  ctx.lineWidth = o.lw ?? 2.5
  ctx.lineCap = 'round'
  if (o.dash) {
    ctx.setLineDash(o.dash)
    ctx.lineDashOffset = -(o.flow ?? 0) * 40
  }
  ctx.beginPath()
  ctx.moveTo(x1, y1)
  ctx.lineTo(ex, ey)
  ctx.stroke()
  if (o.head !== false && p > 0.15) {
    const a = Math.atan2(y2 - y1, x2 - x1)
    const s = 13
    ctx.setLineDash([])
    ctx.beginPath()
    ctx.moveTo(ex, ey)
    ctx.lineTo(ex - s * Math.cos(a - 0.45), ey - s * Math.sin(a - 0.45))
    ctx.lineTo(ex - s * Math.cos(a + 0.45), ey - s * Math.sin(a + 0.45))
    ctx.closePath()
    ctx.fill()
  }
  ctx.restore()
}

function check(
  ctx: Ctx,
  x: number,
  y: number,
  s: number,
  color: string,
  p = 1,
) {
  if (p <= 0) return
  ctx.save()
  ctx.strokeStyle = color
  ctx.lineWidth = s * 0.16
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  const pts: [number, number][] = [
    [x - s * 0.35, y],
    [x - s * 0.1, y + s * 0.25],
    [x + s * 0.38, y - s * 0.28],
  ]
  const l1 = Math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
  const l2 = Math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
  const total = (l1 + l2) * clamp(p)
  ctx.beginPath()
  ctx.moveTo(...pts[0])
  if (total <= l1) {
    const k = total / l1
    ctx.lineTo(lerp(pts[0][0], pts[1][0], k), lerp(pts[0][1], pts[1][1], k))
  } else {
    ctx.lineTo(...pts[1])
    const k = (total - l1) / l2
    ctx.lineTo(lerp(pts[1][0], pts[2][0], k), lerp(pts[1][1], pts[2][1], k))
  }
  ctx.stroke()
  ctx.restore()
}

function cross(
  ctx: Ctx,
  x: number,
  y: number,
  s: number,
  color: string,
  p = 1,
) {
  if (p <= 0) return
  ctx.save()
  ctx.strokeStyle = color
  ctx.lineWidth = s * 0.16
  ctx.lineCap = 'round'
  const h = s * 0.32
  const k1 = clamp(p * 2)
  const k2 = clamp(p * 2 - 1)
  ctx.beginPath()
  ctx.moveTo(x - h, y - h)
  ctx.lineTo(lerp(x - h, x + h, k1), lerp(y - h, y + h, k1))
  if (k2 > 0) {
    ctx.moveTo(x + h, y - h)
    ctx.lineTo(lerp(x + h, x - h, k2), lerp(y - h, y + h, k2))
  }
  ctx.stroke()
  ctx.restore()
}

function dot(
  ctx: Ctx,
  x: number,
  y: number,
  r: number,
  color: string,
  alpha = 1,
) {
  ctx.save()
  ctx.globalAlpha *= alpha
  ctx.fillStyle = color
  ctx.beginPath()
  ctx.arc(x, y, r, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()
}

function ring(
  ctx: Ctx,
  x: number,
  y: number,
  r: number,
  color: string,
  lw = 2.5,
  dash?: number[],
) {
  ctx.save()
  ctx.strokeStyle = color
  ctx.lineWidth = lw
  if (dash) ctx.setLineDash(dash)
  ctx.beginPath()
  ctx.arc(x, y, r, 0, Math.PI * 2)
  ctx.stroke()
  ctx.restore()
}

function pill(
  ctx: Ctx,
  label: string,
  cx: number,
  cy: number,
  o: { color?: string; fill?: string; size?: number; alpha?: number } = {},
) {
  ctx.save()
  ctx.globalAlpha *= o.alpha ?? 1
  font(ctx, o.size ?? 17, 500, true)
  const w = ctx.measureText(label).width + 30
  const h = (o.size ?? 17) + 18
  box(ctx, cx - w / 2, cy - h / 2, w, h, {
    fill: o.fill ?? C.panel,
    stroke: o.color ?? C.ink,
    r: h / 2,
    lw: 1.5,
  })
  text(ctx, label, cx, cy + 1, {
    size: o.size ?? 17,
    weight: 500,
    mono: true,
    color: o.color ?? C.ink,
    align: 'center',
  })
  ctx.restore()
  return w
}

/** Little "repository" glyph: a book with a bookmark. */
function repoGlyph(ctx: Ctx, x: number, y: number, s: number, color: string) {
  ctx.save()
  ctx.strokeStyle = color
  ctx.lineWidth = s * 0.11
  ctx.lineJoin = 'round'
  rrect(ctx, x, y, s * 0.8, s, s * 0.12)
  ctx.stroke()
  ctx.beginPath()
  ctx.moveTo(x, y + s * 0.75)
  ctx.lineTo(x + s * 0.8, y + s * 0.75)
  ctx.stroke()
  ctx.fillStyle = color
  ctx.beginPath()
  ctx.moveTo(x + s * 0.2, y + s * 0.75)
  ctx.lineTo(x + s * 0.2, y + s * 1.15)
  ctx.lineTo(x + s * 0.3, y + s * 1.05)
  ctx.lineTo(x + s * 0.4, y + s * 1.15)
  ctx.lineTo(x + s * 0.4, y + s * 0.75)
  ctx.fill()
  ctx.restore()
}

// ── chrome (shared frame) ──────────────────────────────────────────
function chrome(ctx: Ctx, index: number, t: number) {
  const scene = scenes[index]
  ctx.fillStyle = C.paper
  ctx.fillRect(0, 0, UNIT, UNIT)

  // top bar
  dot(ctx, 76, 64, 7, C.accent)
  text(ctx, 'repository bootstrap', 94, 65, {
    size: 19,
    weight: 500,
    mono: true,
  })
  text(
    ctx,
    `${String(index + 1).padStart(2, '0')} / ${String(scenes.length).padStart(2, '0')}`,
    924,
    65,
    {
      size: 19,
      mono: true,
      color: C.muted,
      align: 'right',
    },
  )

  // kicker + headline
  const k = at(t, 0.05, 0.6)
  ctx.save()
  ctx.globalAlpha = k
  ctx.translate(0, (1 - k) * 14)
  text(ctx, `— ${scene.kicker}`, 76, 138, {
    size: 19,
    mono: true,
    color: C.accent,
    weight: 500,
  })
  font(ctx, 50, 650)
  const lines = wrap(ctx, scene.headline, 850)
  lines.forEach((l, i) =>
    text(ctx, l, 74, 196 + i * 60, { size: 50, weight: 650 }),
  )
  ctx.restore()

  // footer
  ctx.save()
  ctx.strokeStyle = C.line
  ctx.lineWidth = 1.5
  ctx.beginPath()
  ctx.moveTo(76, 912)
  ctx.lineTo(924, 912)
  ctx.stroke()
  ctx.restore()
  text(ctx, 'github.com/mojtaba-arvin/github-repository-bootstrap', 76, 944, {
    size: 17,
    mono: true,
    color: C.muted,
  })
  // scene progress
  const segW = 22
  for (let i = 0; i < scenes.length; i++) {
    const x = 924 - (scenes.length - i) * (segW + 6) + 6
    box(ctx, x, 940, segW, 6, { fill: C.line, r: 3 })
    const fill = i < index ? 1 : i === index ? clamp(t / scene.duration) : 0
    if (fill > 0) box(ctx, x, 940, segW * fill, 6, { fill: C.ink, r: 3 })
  }
}

// ── scenes ─────────────────────────────────────────────────────────
function scene1(ctx: Ctx, t: number) {
  // repository (left)
  const lost = at(t, 2.6, 0.8)
  box(ctx, 90, 430, 300, 250, {
    fill: C.panel,
    stroke: lost > 0.5 ? C.muted : C.ink,
    dash: lost > 0.5 ? [8, 8] : undefined,
  })
  repoGlyph(ctx, 120, 460, 30, lost > 0.5 ? C.muted : C.ink)
  text(ctx, 'repository', 162, 478, {
    size: 22,
    weight: 600,
    color: lost > 0.5 ? C.muted : C.ink,
  })
  text(ctx, 'code · issues · actions', 120, 530, {
    size: 16,
    mono: true,
    color: C.muted,
  })

  // ownership token
  const tokenX = 240
  const tokenAlpha = 1 - lost
  box(ctx, tokenX - 95, 585, 190, 56, {
    fill: C.accentSoft,
    stroke: C.accent,
    r: 28,
    alpha: tokenAlpha,
  })
  text(ctx, 'ownership', tokenX, 614, {
    size: 19,
    mono: true,
    weight: 600,
    color: C.accent,
    align: 'center',
    alpha: tokenAlpha,
  })
  if (lost > 0) {
    box(ctx, 145, 585, 190, 56, {
      stroke: C.danger,
      dash: [6, 6],
      r: 28,
      alpha: lost,
    })
    text(ctx, 'ownership?', 240, 614, {
      size: 19,
      mono: true,
      weight: 600,
      color: C.danger,
      align: 'center',
      alpha: lost,
    })
  }

  // new control planes (right)
  const items = ['Agent Manager', 'State Server', 'External Queue']
  items.forEach((label, i) => {
    const p = at(t, 0.5 + i * 0.45, 0.55)
    const y = 330 + i * 160
    ctx.save()
    ctx.globalAlpha = p
    ctx.translate((1 - p) * 30, 0)
    box(ctx, 600, y, 310, 110, {
      fill: lost > 0.5 ? C.ink : C.panel,
      stroke: C.ink,
    })
    text(ctx, label, 630, y + 42, {
      size: 24,
      weight: 600,
      color: lost > 0.5 ? C.paper : C.ink,
    })
    text(ctx, 'new control plane', 630, y + 76, {
      size: 15,
      mono: true,
      color: lost > 0.5 ? C.onInkMuted : C.muted,
    })
    ctx.restore()
    arrow(ctx, 392, 555, 594, y + 55, {
      progress: at(t, 0.8 + i * 0.45, 0.6),
      color: lost > 0.5 ? C.danger : C.ink,
      dash: [8, 8],
      flow: t,
      lw: 2,
    })
  })

  const cap = at(t, 3.4, 0.6)
  text(ctx, 'they all trade away the same thing', 90, 830, {
    size: 20,
    mono: true,
    color: C.danger,
    alpha: cap,
  })
  ctx.save()
  ctx.globalAlpha = cap
  ctx.strokeStyle = C.danger
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(90, 852)
  ctx.lineTo(lerp(90, 495, cap), 852)
  ctx.stroke()
  ctx.restore()
}

function scene2(ctx: Ctx, t: number) {
  // rejected infrastructure
  const rejected = ['no manager', 'no database', 'no external service']
  let x = 90
  rejected.forEach((label, i) => {
    const p = at(t, 0.3 + i * 0.3, 0.45)
    ctx.save()
    ctx.globalAlpha = p
    font(ctx, 17, 500, true)
    const w = ctx.measureText(label).width + 30
    pill(ctx, label, x + w / 2, 340, { color: C.muted, fill: C.paper })
    const s = at(t, 0.6 + i * 0.3, 0.4)
    ctx.strokeStyle = C.danger
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.moveTo(x + 12, 341)
    ctx.lineTo(lerp(x + 12, x + w - 12, s), 341)
    ctx.stroke()
    ctx.restore()
    x += w + 14
  })

  // repository frame
  const f = at(t, 1.2, 0.7)
  box(ctx, 76, 400, 848, 470, {
    fill: C.panel,
    stroke: C.accent,
    lw: 2.5,
    alpha: f,
  })
  ctx.save()
  ctx.globalAlpha = f
  repoGlyph(ctx, 104, 424, 24, C.accent)
  text(ctx, 'your repository', 140, 438, {
    size: 20,
    weight: 600,
    color: C.accent,
  })
  text(ctx, 'single source of truth', 896, 438, {
    size: 16,
    mono: true,
    color: C.muted,
    align: 'right',
  })
  ctx.restore()

  // the issue (state)
  const ip = at(t, 1.7, 0.6)
  ctx.save()
  ctx.globalAlpha = ip
  ctx.translate(0, (1 - ip) * 16)
  box(ctx, 110, 480, 400, 350, { fill: C.sheet, stroke: C.ink, lw: 2 })
  dot(ctx, 140, 516, 9, C.accent)
  text(ctx, 'Open', 158, 517, { size: 17, weight: 600, color: C.accent })
  text(ctx, 'Issue · bootstrap state', 214, 517, { size: 17, weight: 600 })
  ctx.strokeStyle = C.line
  ctx.lineWidth = 1.5
  ctx.beginPath()
  ctx.moveTo(110, 548)
  ctx.lineTo(510, 548)
  ctx.stroke()
  ctx.restore()

  const fields: [string, string][] = [
    ['contract', 'v1 · strict'],
    ['snapshot', 'rebuilt'],
    ['claims', 'refs/claims/*'],
    ['tasks', '3 open · 1 done'],
    ['written by', 'workflow'],
  ]
  fields.forEach(([k, v], i) => {
    const p = at(t, 3.0 + i * 0.32, 0.4)
    const y = 588 + i * 48
    text(ctx, k, 140, y, { size: 17, mono: true, color: C.muted, alpha: ip })
    if (p > 0) {
      box(ctx, 290, y - 15, 196 * p, 30, { fill: C.accentSoft, r: 6 })
      text(ctx, v, 300, y + 1, {
        size: 16,
        mono: true,
        color: C.accent,
        weight: 600,
        alpha: p,
      })
    } else {
      box(ctx, 290, y - 15, 196, 30, {
        stroke: C.line,
        dash: [4, 4],
        r: 6,
        alpha: ip,
      })
    }
  })

  // the workflow (writer)
  const wp = at(t, 2.1, 0.6)
  ctx.save()
  ctx.globalAlpha = wp
  ctx.translate(0, (1 - wp) * 16)
  box(ctx, 610, 590, 280, 150, { fill: C.ink, stroke: C.ink })
  text(ctx, 'workflow.yml', 636, 628, {
    size: 20,
    mono: true,
    weight: 600,
    color: C.paper,
  })
  text(ctx, 'event-driven', 636, 664, {
    size: 16,
    mono: true,
    color: C.onInkMuted,
  })
  text(ctx, 'owns the write path', 636, 700, {
    size: 16,
    mono: true,
    color: C.onInkAccent,
  })
  ctx.restore()

  // events coming in
  const events = ['push', 'issues', 'dispatch']
  events.forEach((e, i) => {
    const ep = at(t, 2.5 + i * 0.2, 0.5)
    const ex = 640 + i * 92
    text(ctx, e, ex + 20, 492, {
      size: 15,
      mono: true,
      color: C.muted,
      align: 'center',
      alpha: ep,
    })
    arrow(ctx, ex + 20, 510, ex + 20, 582, {
      progress: ep,
      color: C.muted,
      lw: 1.8,
      dash: [4, 6],
      flow: t,
    })
  })

  // write arrow
  const w = at(t, 2.9, 0.6)
  arrow(ctx, 604, 665, 518, 665, { progress: w, color: C.accent, lw: 3 })
  text(ctx, 'write', 561, 645, {
    size: 15,
    mono: true,
    color: C.accent,
    align: 'center',
    alpha: w,
  })
}

function scene3(ctx: Ctx, t: number) {
  // snapshot (center)
  box(ctx, 400, 430, 250, 300, { fill: C.sheet, stroke: C.ink, lw: 2 })
  dot(ctx, 428, 464, 8, C.accent)
  text(ctx, 'snapshot', 446, 465, { size: 19, weight: 600 })
  for (let i = 0; i < 5; i++) {
    const pulse = 0.5 + 0.5 * Math.sin(t * 3 - i * 0.6)
    box(ctx, 428, 505 + i * 42, 190 - (i % 2) * 50, 18, {
      fill: C.accentSoft,
      r: 5,
      alpha: 0.6 + 0.4 * pulse * at(t, 1.6, 0.5),
    })
  }

  // workflow (right) — the only writer
  const wp = at(t, 0.3, 0.6)
  ctx.save()
  ctx.globalAlpha = wp
  box(ctx, 742, 520, 182, 120, { fill: C.ink, stroke: C.ink })
  text(ctx, 'workflow', 833, 566, {
    size: 20,
    mono: true,
    weight: 600,
    color: C.paper,
    align: 'center',
  })
  text(ctx, 'sole writer', 833, 598, {
    size: 15,
    mono: true,
    color: C.onInkAccent,
    align: 'center',
  })
  ctx.restore()
  arrow(ctx, 736, 580, 658, 580, {
    progress: at(t, 0.8, 0.5),
    color: C.accent,
    lw: 3.5,
  })
  text(ctx, 'write', 697, 556, {
    size: 15,
    mono: true,
    color: C.accent,
    align: 'center',
    alpha: at(t, 0.9, 0.5),
  })

  // agents (left) — readers only
  const agents = [
    { y: 450, name: 'agent A', fail: null as null | string, failAt: 0 },
    { y: 580, name: 'agent B', fail: 'crashed', failAt: 2.4 },
    { y: 710, name: 'agent C', fail: 'lost context', failAt: 3.1 },
  ]
  agents.forEach((a, i) => {
    const p = at(t, 0.5 + i * 0.25, 0.5)
    const failed = a.fail ? at(t, a.failAt, 0.4) : 0
    const col = failed > 0.5 ? C.danger : C.ink
    ctx.save()
    ctx.globalAlpha = p
    dot(ctx, 150, a.y, 34, failed > 0.5 ? C.dangerSoft : C.panel)
    ring(ctx, 150, a.y, 34, col, 2.5, failed > 0.5 ? [5, 5] : undefined)
    text(ctx, a.name, 150, a.y + 56, {
      size: 15,
      mono: true,
      color: C.muted,
      align: 'center',
    })
    if (failed > 0) cross(ctx, 150, a.y, 40, C.danger, failed)
    else {
      // face-ish: two dots
      dot(ctx, 140, a.y - 4, 3.5, C.ink)
      dot(ctx, 160, a.y - 4, 3.5, C.ink)
    }
    if (a.fail && failed > 0) {
      text(ctx, a.fail, 150, a.y - 50, {
        size: 15,
        mono: true,
        color: C.danger,
        align: 'center',
        alpha: failed,
      })
    }
    ctx.restore()
    // read arrows (snapshot → agent)
    arrow(ctx, 394, lerp(500, 660, i / 2), 194, a.y, {
      progress: at(t, 1.2 + i * 0.2, 0.6),
      color: failed > 0.5 ? C.line : C.muted,
      dash: [6, 8],
      flow: -t,
      lw: 2,
    })
  })
  text(ctx, 'read only', 296, 410, {
    size: 15,
    mono: true,
    color: C.muted,
    align: 'center',
    alpha: at(t, 1.4, 0.5),
  })

  // counters
  const c = at(t, 3.9, 0.6)
  box(ctx, 400, 780, 524, 70, { fill: C.panel, stroke: C.line, alpha: c })
  text(ctx, 'canonical writers', 426, 816, {
    size: 17,
    mono: true,
    color: C.muted,
    alpha: c,
  })
  text(ctx, '1', 620, 816, {
    size: 26,
    mono: true,
    weight: 700,
    color: C.accent,
    alpha: c,
  })
  text(ctx, 'competing', 680, 816, {
    size: 17,
    mono: true,
    color: C.muted,
    alpha: c,
  })
  text(ctx, '0', 800, 816, {
    size: 26,
    mono: true,
    weight: 700,
    color: C.ink,
    alpha: c,
  })
}

function panel(
  ctx: Ctx,
  x: number,
  y: number,
  w: number,
  h: number,
  n: string,
  title: string,
  p: number,
) {
  ctx.save()
  ctx.globalAlpha *= p
  ctx.translate(0, (1 - p) * 14)
  box(ctx, x, y, w, h, { fill: C.panel, stroke: C.line, lw: 1.5 })
  text(ctx, n, x + 22, y + 32, {
    size: 15,
    mono: true,
    color: C.accent,
    weight: 600,
  })
  text(ctx, title, x + 56, y + 32, { size: 17, mono: true, weight: 600 })
  ctx.restore()
}

function scene4(ctx: Ctx, t: number) {
  const W = 410
  const H = 255
  const X1 = 76
  const X2 = 514
  const Y1 = 300
  const Y2 = 580

  // a. single queue
  const pa = at(t, 0.2, 0.5)
  panel(ctx, X1, Y1, W, H, '01', 'single writer queue', pa)
  if (pa > 0) {
    ctx.save()
    ctx.globalAlpha = pa
    box(ctx, X1 + 30, Y1 + 120, 250, 56, {
      stroke: C.line,
      r: 10,
      dash: [5, 5],
    })
    box(ctx, X1 + 300, Y1 + 104, 86, 88, { fill: C.ink, r: 12 })
    text(ctx, 'writer', X1 + 343, Y1 + 148, {
      size: 15,
      mono: true,
      color: C.paper,
      align: 'center',
    })
    const period = 0.9
    for (let i = 0; i < 6; i++) {
      const phase = (t / period + i) % 6
      const px = X1 + 40 + phase * 46
      const inWriter = px > X1 + 270
      if (inWriter) continue
      box(ctx, px, Y1 + 132, 32, 32, {
        fill: i % 2 ? C.accent : C.ink,
        r: 7,
        alpha: clamp((X1 + 270 - px) / 30),
      })
    }
    text(ctx, 'one at a time · in order', X1 + 30, Y1 + 220, {
      size: 15,
      mono: true,
      color: C.muted,
    })
    ctx.restore()
  }

  // b. rebuild from scratch
  const pb = at(t, 0.6, 0.5)
  panel(ctx, X2, Y1, W, H, '02', 'rebuild from scratch', pb)
  if (pb > 0) {
    ctx.save()
    ctx.globalAlpha = pb
    const cyc = 2.6
    const local = (t % cyc) / cyc
    const refresh = Math.floor(t / cyc) + 1
    for (let i = 0; i < 4; i++) {
      const full = [300, 220, 260, 180][i]
      // drain 0–0.3, rebuild 0.35–0.85 staggered
      const drain = 1 - easeInOut(local / 0.25)
      const build = easeOut((local - 0.35 - i * 0.08) / 0.3)
      const k = local < 0.3 ? drain : build
      const by = Y1 + 76 + i * 34
      box(ctx, X2 + 30, by, 300, 20, { fill: C.paper, r: 5 })
      if (k > 0.01)
        box(ctx, X2 + 30, by, full * k, 20, {
          fill: local < 0.3 ? C.muted : C.accent,
          r: 5,
        })
    }
    text(ctx, `refresh #${refresh}`, X2 + 30, Y1 + 222, {
      size: 15,
      mono: true,
      color: C.muted,
    })
    text(ctx, local < 0.3 ? 'discard' : 'derive', X2 + 380, Y1 + 222, {
      size: 15,
      mono: true,
      color: local < 0.3 ? C.danger : C.accent,
      align: 'right',
      weight: 600,
    })
    ctx.restore()
  }

  // c. atomic create-ref
  const pc = at(t, 1.0, 0.5)
  panel(ctx, X1, Y2, W, H, '03', 'atomic create-ref', pc)
  if (pc > 0) {
    ctx.save()
    ctx.globalAlpha = pc
    const cyc = 3.2
    const local = (((t - 1.0) % cyc) + cyc) % cyc
    const refX = X1 + 300
    const refY = Y2 + 135
    box(ctx, refX - 10, refY - 34, 100, 68, {
      fill: C.sheet,
      stroke: C.ink,
      r: 10,
    })
    text(ctx, 'refs/', refX + 40, refY - 10, {
      size: 14,
      mono: true,
      color: C.muted,
      align: 'center',
    })
    text(ctx, 'claims/42', refX + 40, refY + 12, {
      size: 14,
      mono: true,
      weight: 600,
      align: 'center',
    })
    const racers = [
      { y: refY - 45, arrive: 0.9, win: true },
      { y: refY + 45, arrive: 1.3, win: false },
    ]
    racers.forEach((r, i) => {
      const k = easeInOut(local / r.arrive)
      const sx = X1 + 50
      const ex = refX - 30
      const cx = lerp(sx, ex, k)
      const cy = lerp(r.y, refY + (i ? 14 : -14), k)
      const done = local > r.arrive
      dot(
        ctx,
        cx,
        cy,
        16,
        done ? (r.win ? C.accentSoft : C.dangerSoft) : C.panel,
      )
      ring(ctx, cx, cy, 16, done ? (r.win ? C.accent : C.danger) : C.ink, 2)
      text(ctx, i ? 'B' : 'A', cx, cy + 1, {
        size: 14,
        mono: true,
        weight: 700,
        align: 'center',
        color: done ? (r.win ? C.accent : C.danger) : C.ink,
      })
      if (done) {
        const fade = at(local, r.arrive, 0.25)
        text(
          ctx,
          r.win ? 'A · 201 created' : 'B · 422 exists',
          X1 + 30 + i * 190,
          Y2 + 226,
          {
            size: 15,
            mono: true,
            weight: 600,
            color: r.win ? C.accent : C.danger,
            alpha: fade,
          },
        )
      }
    })
    ctx.restore()
  }

  // d. fail closed
  const pd = at(t, 1.4, 0.5)
  panel(ctx, X2, Y2, W, H, '04', 'fail closed', pd)
  if (pd > 0) {
    ctx.save()
    ctx.globalAlpha = pd
    const rows: [string, string, string][] = [
      ['known', 'proceed', C.accent],
      ['ambiguous', 'stop', C.danger],
      ['unknown', 'stop', C.danger],
    ]
    rows.forEach(([state, action, col], i) => {
      const p = at(t, 1.9 + i * 0.5, 0.4)
      const y = Y2 + 88 + i * 52
      text(ctx, state, X2 + 30, y, { size: 17, mono: true, alpha: p })
      arrow(ctx, X2 + 170, y, X2 + 240, y, {
        progress: p,
        color: C.muted,
        lw: 1.8,
      })
      box(ctx, X2 + 254, y - 17, 124, 34, {
        fill: col === C.accent ? C.accentSoft : C.dangerSoft,
        r: 17,
        alpha: p,
      })
      text(ctx, action, X2 + 316, y + 1, {
        size: 16,
        mono: true,
        weight: 600,
        color: col,
        align: 'center',
        alpha: p,
      })
    })
    ctx.restore()
  }

  // punchline
  const pp = at(t, 3.8, 0.7)
  ctx.save()
  ctx.globalAlpha = pp
  ctx.translate(0, (1 - pp) * 10)
  text(ctx, 'Absence is never proof.', 500, 878, {
    size: 30,
    weight: 650,
    align: 'center',
  })
  ctx.restore()
}

function scene5(ctx: Ctx, t: number) {
  // snapshot in the repo (top center)
  const sp = at(t, 0.2, 0.6)
  box(ctx, 76, 300, 848, 150, {
    fill: C.panel,
    stroke: C.accent,
    lw: 2.5,
    alpha: sp,
  })
  ctx.save()
  ctx.globalAlpha = sp
  repoGlyph(ctx, 104, 326, 24, C.accent)
  text(ctx, 'repository', 140, 340, { size: 20, weight: 600, color: C.accent })
  box(ctx, 380, 330, 300, 90, { fill: C.sheet, stroke: C.ink, r: 12 })
  dot(ctx, 406, 358, 7, C.accent)
  text(ctx, 'Issue · snapshot', 422, 359, { size: 17, weight: 600 })
  text(ctx, 'tasks · claims · next step', 406, 393, {
    size: 14,
    mono: true,
    color: C.muted,
  })
  box(ctx, 720, 345, 170, 60, { fill: C.ink, r: 12 })
  text(ctx, 'workflow', 805, 376, {
    size: 17,
    mono: true,
    weight: 600,
    color: C.paper,
    align: 'center',
  })
  arrow(ctx, 714, 375, 688, 375, { color: C.accent, lw: 3 })
  ctx.restore()

  // timeline
  const tl = at(t, 0.7, 1.2)
  const y = 590
  ctx.save()
  ctx.strokeStyle = C.line
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(90, y)
  ctx.lineTo(lerp(90, 910, tl), y)
  ctx.stroke()
  ctx.restore()

  // session 1
  const s1 = clamp((t - 0.9) / 1.1)
  box(ctx, 90, y - 9, 290 * s1, 18, { fill: C.ink, r: 9 })
  text(ctx, 'session 1', 90, y - 40, {
    size: 16,
    mono: true,
    color: C.muted,
    alpha: at(t, 0.9, 0.4),
  })
  const crash = at(t, 2.0, 0.4)
  if (crash > 0) {
    dot(ctx, 392, y, 22, C.dangerSoft, crash)
    cross(ctx, 392, y, 30, C.danger, crash)
    text(ctx, 'crash', 392, y + 46, {
      size: 15,
      mono: true,
      color: C.danger,
      align: 'center',
      alpha: crash,
    })
  }

  // recover from repository
  const rec = at(t, 2.6, 0.7)
  arrow(ctx, 530, 428, 530, y - 30, {
    progress: rec,
    color: C.accent,
    lw: 3,
    dash: [7, 7],
    flow: t,
  })
  text(ctx, 'recover', 548, 505, {
    size: 16,
    mono: true,
    weight: 600,
    color: C.accent,
    alpha: rec,
  })

  // session 2
  const s2 = clamp((t - 3.2) / 1.1)
  box(ctx, 510, y - 9, 400 * s2, 18, { fill: C.accent, r: 9 })
  text(ctx, 'session 2 · resumes', 640, y - 40, {
    size: 16,
    mono: true,
    color: C.accent,
    alpha: at(t, 3.2, 0.4),
  })

  // outcomes
  const o1 = at(t, 4.1, 0.5)
  const o2 = at(t, 4.6, 0.5)
  check(ctx, 112, 700, 34, C.accent, o1)
  text(ctx, 'The agent is no longer amnesiac.', 146, 700, {
    size: 26,
    weight: 600,
    alpha: o1,
  })
  check(ctx, 112, 762, 34, C.accent, o2)
  text(ctx, 'The repository never loses control.', 146, 762, {
    size: 26,
    weight: 600,
    alpha: o2,
  })

  const o3 = at(t, 5.2, 0.5)
  text(ctx, 'no manager · no database · no external service', 90, 846, {
    size: 17,
    mono: true,
    color: C.muted,
    alpha: o3,
  })
}

const sceneFns = [scene1, scene2, scene3, scene4, scene5]

/**
 * Draw one frame. `ctx` must already be scaled so 1 unit = size / 1000 px.
 * `t` is seconds since the start of scene `index`.
 */
export function drawFrame(
  ctx: Ctx,
  index: number,
  t: number,
  theme: DiagramTheme = 'dark',
) {
  Object.assign(C, PALETTES[theme])
  const scene = scenes[index]
  chrome(ctx, index, t)
  // gentle fade at the edges of each scene
  const fadeIn = at(t, 0, 0.35)
  const fadeOut = 1 - clamp((t - (scene.duration - 0.35)) / 0.35)
  ctx.save()
  ctx.globalAlpha = Math.min(fadeIn, fadeOut)
  sceneFns[index](ctx, t)
  ctx.restore()
}

/** Map a time in the whole loop to a (scene, local time) pair. */
export function locate(globalT: number) {
  let acc = 0
  for (let i = 0; i < scenes.length; i++) {
    if (globalT < acc + scenes[i].duration)
      return { index: i, t: globalT - acc }
    acc += scenes[i].duration
  }
  const last = scenes.length - 1
  return { index: last, t: scenes[last].duration }
}

export async function ensureFonts() {
  if (typeof document === 'undefined' || !document.fonts) return
  await Promise.all([
    document.fonts.load(`650 50px Inter`),
    document.fonts.load(`600 20px Inter`),
    document.fonts.load(`400 20px "JetBrains Mono"`),
    document.fonts.load(`600 20px "JetBrains Mono"`),
  ]).catch(() => undefined)
}
