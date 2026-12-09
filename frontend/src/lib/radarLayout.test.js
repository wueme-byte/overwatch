import { describe, expect, it } from 'vitest'
import { BOX, groupModels, isCrafted, layoutRadar, nearestPoint } from './radarLayout'

describe('radarLayout', () => {
  it('крафтовые уровни узнаются по слову, обычные — по проценту', () => {
    expect(isCrafted('Epic')).toBe(true)
    expect(isCrafted('0.5%')).toBe(false)
    expect(isCrafted(undefined)).toBe(false)
  })

  it('в центре — самые редкие, вокруг — сектор на каждый процент', () => {
    const rarity = { A: '0.5%', B: '0.5%', C: '1%', D: '2%', E: '2%' }
    const { hub, groups } = groupModels(Object.keys(rarity), rarity, false)
    expect(hub).toEqual(['A', 'B'])
    expect(groups.map(g => [g.label, g.names])).toEqual([['1%', ['C']], ['2%', ['D', 'E']]])
  })

  it('много разных процентов — общая шкала; без редкости — сектор «?»', () => {
    const pcts = [0.2, 0.4, 0.6, 1, 1.3, 2.1, 3.1, 6]
    const rarity = Object.fromEntries(pcts.map((p, i) => [`M${i}`, `${p}%`]))
    const { hub, groups } = groupModels([...Object.keys(rarity), 'X'], rarity, false)
    expect(hub).toEqual(['M0'])
    expect(groups.at(-1)).toEqual({ label: '?', names: ['X'] })
    expect(groups.map(g => g.label)).toContain('> 5%')
  })

  it('каждая модель на радаре, внутри квадрата, и находится пальцем', () => {
    const names = Array.from({ length: 60 }, (_, i) => `M${i}`)
    const rarity = Object.fromEntries(names.map((n, i) => [n, `${(i % 7) + 1}%`]))
    const { points, size } = layoutRadar(groupModels(names, rarity, false))
    expect(new Set(points.map(p => p.name))).toEqual(new Set(names))
    for (const p of points) {
      expect(p.x).toBeGreaterThan(0); expect(p.x).toBeLessThan(BOX)
      expect(p.y).toBeGreaterThan(0); expect(p.y).toBeLessThan(BOX)
    }
    expect(nearestPoint(points, points[5].x, points[5].y, size).name).toBe(points[5].name)
    expect(nearestPoint(points, -500, -500, size)).toBe(null)
  })
})
