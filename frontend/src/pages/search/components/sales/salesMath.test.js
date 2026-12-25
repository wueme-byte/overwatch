import { expect, test } from 'vitest'
import { DAY, ago, priceRange, startPeriod, summary, timesSold } from './salesMath'

const NOW = 1_798_000_000
const sales = (...prices) => prices.map((p, i) => ({ n: i, p, t: NOW - i * DAY }))

test('starts with the shortest period that has enough sales', () => {
  expect(startPeriod(sales(...Array(8).fill(1)), NOW)).toBe(7)
  expect(startPeriod(sales(...Array(8).fill(1)).map(s => ({ ...s, t: s.t - 10 * DAY })), NOW)).toBe(30)
  expect(startPeriod(sales(1, 2), NOW)).toBe(90)
})

test('summary counts sales above the lot price', () => {
  expect(summary(sales(10, 12, 14), 11, NOW)).toEqual({ typical: 12, higher: 2, total: 3, pace: ['day', 2] })
  expect(summary([{ n: 1, p: 5, t: NOW - 60 * DAY }], 5, NOW)).toEqual({ typical: 5, higher: 0, total: 1, pace: ['rare'] })
})

test('one odd sale does not flatten the chart, the lot is always inside', () => {
  const [lo, hi] = priceRange(sales(0.5, 190, 200, 205, 210, 220, 900), 150)
  expect(lo).toBeGreaterThan(100)
  expect(lo).toBeLessThan(150)
  expect(hi).toBeLessThan(300)
  const [a, b] = priceRange(sales(10), 10)
  expect(b).toBeGreaterThan(a)
})

test('repeat sales and time', () => {
  expect(timesSold([{ n: 7 }, { n: 7 }, { n: 8 }])).toEqual({ 7: 2, 8: 1 })
  expect(ago(NOW, NOW)).toEqual(['m', 1])
  expect(ago(NOW - 5 * 3600, NOW)).toEqual(['h', 5])
  expect(ago(NOW - 3 * DAY, NOW)).toEqual(['d', 3])
})
