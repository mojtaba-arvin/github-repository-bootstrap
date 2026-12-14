import { GIFEncoder, applyPalette, quantize } from 'gifenc'
import type { Palette } from 'gifenc'
import { UNIT, drawFrame, ensureFonts } from './render'
import type { DiagramTheme } from './render'
import { scenes } from './scenes'

export interface GifOptions {
  /** Output width/height in pixels (square). */
  size: number
  fps: number
  /** Scene indexes to include, in order. */
  sceneIndexes: number[]
  /** Color theme to render, matching the page. */
  theme: DiagramTheme
  onProgress?: (fraction: number) => void
  signal?: AbortSignal
}

const tick = () => new Promise((r) => setTimeout(r, 0))

/**
 * Renders the diagram frame-by-frame into an offscreen canvas and encodes
 * an infinitely looping GIF. Uses one global palette and only writes the
 * pixels that changed since the previous frame, which keeps files small
 * enough for social platforms.
 */
export async function exportGif(opts: GifOptions): Promise<Blob> {
  const { size, fps, sceneIndexes, theme, onProgress, signal } = opts
  await ensureFonts()

  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('Canvas is not available in this browser')
  const scale = size / UNIT

  const frames: { index: number; t: number }[] = []
  for (const index of sceneIndexes) {
    const n = Math.round(scenes[index].duration * fps)
    for (let f = 0; f < n; f++) frames.push({ index, t: f / fps })
  }

  const render = (fr: { index: number; t: number }) => {
    ctx.setTransform(scale, 0, 0, scale, 0, 0)
    drawFrame(ctx, fr.index, fr.t, theme)
    return ctx.getImageData(0, 0, size, size).data
  }

  // Build one palette from a sample of frames across the whole animation.
  const samples = Math.min(12, frames.length)
  const sample = new Uint8ClampedArray(size * size * 4 * samples)
  for (let i = 0; i < samples; i++) {
    const fr = frames[Math.floor(((i + 0.5) / samples) * frames.length)]
    sample.set(render(fr), i * size * size * 4)
  }
  const palette: Palette = quantize(sample, 255)
  palette.push([255, 0, 255]) // reserved: transparent "unchanged" pixel
  const transparentIndex = palette.length - 1

  const gif = GIFEncoder()
  const frameDelay = 1000 / fps
  let prev: Uint8Array | null = null
  let pending: { index: Uint8Array; delay: number; first: boolean } | null =
    null

  const flush = () => {
    if (!pending) return
    gif.writeFrame(pending.index, size, size, {
      palette: pending.first ? palette : undefined,
      delay: pending.delay,
      transparent: !pending.first,
      transparentIndex,
      dispose: 1,
    })
    pending = null
  }

  for (let i = 0; i < frames.length; i++) {
    if (signal?.aborted)
      throw new DOMException('Export cancelled', 'AbortError')
    const indexed = applyPalette(render(frames[i]), palette)
    if (!prev) {
      pending = { index: indexed, delay: frameDelay, first: true }
      prev = indexed
    } else {
      const diff = new Uint8Array(indexed.length)
      let changed = false
      for (let p = 0; p < indexed.length; p++) {
        if (indexed[p] === prev[p]) diff[p] = transparentIndex
        else {
          diff[p] = indexed[p]
          changed = true
        }
      }
      if (!changed && pending) {
        pending.delay += frameDelay
      } else {
        flush()
        pending = { index: diff, delay: frameDelay, first: false }
        prev = indexed
      }
    }
    if (i % 4 === 0) {
      onProgress?.(i / frames.length)
      await tick()
    }
  }
  flush()
  gif.finish()
  onProgress?.(1)
  const bytes = gif.bytes()
  return new Blob([new Uint8Array(bytes)], { type: 'image/gif' })
}

export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
