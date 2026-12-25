import { readdirSync, readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { createEye, glance, HOLD_EYE, HOLD_IDLE, MOVE } from './scene'
import { cellsOf, COLS, glyphKey, ROWS } from './shapes'

const DIR = new URL('../../../../../public/glyphs/', import.meta.url)
const SEED = JSON.parse(readFileSync(new URL('../../../../../../supply_seed.json', import.meta.url)))

test('every collection has its gift made of symbols', () => {
  const files = readdirSync(DIR)
  for (const name of Object.keys(SEED)) {
    expect(files, name).toContain(`${glyphKey(name)}.bin`)
    const bytes = readFileSync(new URL(`${glyphKey(name)}.bin`, DIR))
    expect(bytes.length, name).toBe(COLS * ROWS * 4)
    expect(cellsOf(bytes).length, name).toBeGreaterThan(200)
  }
})

function eyeWith(opts) {
  const ctx = new Proxy({}, { get: (o, k) => o[k] ?? (() => ({ addColorStop() {} })), set: (o, k, v) => { o[k] = v; return true } })
  const seen = []
  const eye = createEye({ getContext: () => ctx }, { w: 393, h: 400, cy: 182, eye: 163, gift: 136, onForm: (i, got) => seen.push([i, got]) })
  eye.set({ shapes: [cellsOf(readFileSync(new URL('heroichelmets.bin', DIR)))], ...opts })
  return { seen, play: to => { for (let t = 1; t < to; t += .1) eye.draw(t, 1) }, eye }
}

test('the eye turns into the gift and back by itself', () => {
  const { seen, play } = eyeWith({})
  play(1 + HOLD_EYE + 3 * MOVE + 6)
  expect(seen.map(([i]) => i)).toEqual([0, 1, 0])
  expect(seen.some(([, got]) => got)).toBe(false)
})

test('the eye glances to both sides and at the person', () => {
  const xs = Array.from({ length: 600 }, (_, i) => glance(i / 10)[0])
  expect(Math.min(...xs)).toBeLessThan(-.2)
  expect(Math.max(...xs)).toBeGreaterThan(.2)
  expect(xs).toContain(0)
  expect(Math.max(...xs.map(Math.abs))).toBeLessThan(.4)
})

test('with no orders the eye mostly looks around and shows a gift now and then', () => {
  const idle = eyeWith({ idle: true })
  idle.play(1 + HOLD_IDLE - 1)
  expect(idle.seen).toEqual([[0, false]])
  idle.play(1 + HOLD_IDLE + 2 * MOVE + 1)
  expect(idle.seen.at(-1)).toEqual([1, false])
})

test('a sleeping eye stays shut, a purchase is shown at once', () => {
  const off = eyeWith({ off: true })
  off.play(20)
  expect(off.seen).toEqual([[0, false]])
  const won = eyeWith({ won: 1 })
  won.play(4)
  expect(won.seen.at(-1)).toEqual([1, true])
})
