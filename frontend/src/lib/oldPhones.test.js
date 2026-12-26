import { readdirSync, readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { plainColor } from '../../oldPhones'

test('старому iPhone — обычный цвет вместо color-mix', () => {
  expect(plainColor('radial-gradient(circle, color-mix(in srgb, var(--c) 18%, transparent), transparent 55%), #080808'))
    .toBe('radial-gradient(circle, rgba(255, 255, 255, 0.11), transparent 55%), #080808')
  expect(plainColor('1px solid color-mix(in srgb, var(--c, #fff) 45%, transparent)')).toBe('1px solid var(--c, #fff)')
  expect(plainColor('color-mix(in srgb, var(--c) 13%, #0b0912)')).toBe('#0b0912')
})

test('ни один color-mix в стилях не остаётся без замены', () => {
  const src = new URL('../', import.meta.url).pathname
  const files = readdirSync(src, { recursive: true }).filter(f => f.endsWith('.css'))
  const left = files.flatMap(f => plainColor(readFileSync(src + f, 'utf8')).split('\n').filter(l => l.includes('color-mix(')))
  expect(files.length).toBeGreaterThan(3)
  expect(left).toEqual([])
})
