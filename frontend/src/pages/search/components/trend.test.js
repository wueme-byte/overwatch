import { describe, expect, it } from 'vitest'
import { trendColor, trendPct } from './trend'

describe('trend', () => {
  it('процент за неделю от первой точки к последней', () => {
    expect(trendPct([10, 12, 15])).toBeCloseTo(50)
    expect(trendPct([20, 10])).toBeCloseTo(-50)
    expect(trendPct([5])).toBe(null)
    expect(trendPct(undefined)).toBe(null)
  })

  it('цвет: рост зелёный, падение красное, почти ноль серый', () => {
    expect(trendColor(3)).toBe('#34e07a')
    expect(trendColor(-3)).toBe('#ff4d5e')
    expect(trendColor(0.2)).toBe('#a1a1aa')
    expect(trendColor(null)).toBe('#a1a1aa')
  })
})
