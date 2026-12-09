import { describe, expect, it } from 'vitest'
import { ringSegments, REGULAR, MIN_ARC } from './ringLayout'

const C = 2 * Math.PI * 100
const colors = new Map()
const slice = (key, value, count) => ({ key, value, count })

describe('ringSegments', () => {
  it('куски закрывают всё кольцо', () => {
    const slices = [slice('a', 50, 1), slice('b', 30, 4), slice('c', 20, 2)]
    for (const mode of ['value', 'count']) {
      const { sg } = ringSegments({ slices, regular: 3, colors, mode, tonUsd: 0, C })
      expect(sg.reduce((a, s) => a + s.len, 0)).toBeCloseTo(C, 6)
    }
  })

  it('даже крошечная коллекция получает минимум, а дорогая — больше', () => {
    const slices = [slice('big', 1000, 1), slice('tiny', 0.01, 1)]
    const { sg, minL } = ringSegments({ slices, colors, mode: 'value', tonUsd: 0, C })
    expect(minL).toBe(MIN_ARC)
    expect(sg[1].len).toBeGreaterThanOrEqual(MIN_ARC)
    expect(sg[0].len).toBeGreaterThan(sg[1].len)
  })

  it('неулучшенные: серый кусок только в COUNT', () => {
    const slices = [slice('a', 10, 1)]
    const v = ringSegments({ slices, regular: 5, colors, mode: 'value', tonUsd: 0, C }).sg
    const c = ringSegments({ slices, regular: 5, colors, mode: 'count', tonUsd: 0, C }).sg
    expect(v.at(-1)).toMatchObject({ key: REGULAR, len: 0, label: '×5' })
    expect(c.at(-1).len).toBeGreaterThan(0)
  })

  it('подписи: доллары в VALUE при курсе, иначе ×N', () => {
    const slices = [slice('a', 10, 3)]
    expect(ringSegments({ slices, colors, mode: 'value', tonUsd: 2, C }).sg[0].label).toBe('$20')
    expect(ringSegments({ slices, colors, mode: 'value', tonUsd: 0, C }).sg[0].label).toBe('×3')
    expect(ringSegments({ slices, colors, mode: 'count', tonUsd: 2, C }).sg[0].label).toBe('×3')
  })

  it('сотни коллекций: минимум ужимается, кольцо не переполняется', () => {
    const slices = Array.from({ length: 300 }, (_, i) => slice(`c${i}`, 1, 1))
    const { sg, minL } = ringSegments({ slices, colors, mode: 'value', tonUsd: 0, C })
    expect(minL).toBeLessThan(MIN_ARC)
    expect(sg.reduce((a, s) => a + s.len, 0)).toBeCloseTo(C, 6)
  })
})
