import { expect, test } from 'vitest'
import { bestEarly, hitChance, shoot } from './sniperRange'

// числа посчитаны снайпером: gift-sniper, snipe.aim.hit_chance(gap, shots, rate, heat)
test('the same chance as in the sniper', () => {
  for (const [early, shots, rate, heat, want] of [[0, 1, 1, 0.1, 0.78341763], [2, 3, 5, 0.95, 0.71477825], [4, 5, 20, 0.6, 0.55404204], [9, 8, 20, 0.95, 0.63465105], [1, 1, 5, 0.6, 0.12026109]]) {
    expect(hitChance({ early, shots, rate, heat })).toBeCloseTo(want, 6)
  }
})

test('shots land as often as promised', () => {
  let seed = 7
  const rnd = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647 }
  for (const s of [{ early: 0, shots: 1, rate: 1, heat: 0.1 }, { early: 3, shots: 4, rate: 5, heat: 0.95 }, { early: 5, shots: 8, rate: 20, heat: 0.6 }]) {
    let hits = 0
    for (let i = 0; i < 30000; i++) hits += shoot({ target: 777, ...s }, rnd).includes(777)
    expect(Math.abs(hits / 30000 - hitChance(s))).toBeLessThan(0.02)
  }
})

test('a hot number needs an early volley', () => {
  expect(bestEarly({ shots: 1, rate: 1, heat: 0.1 })).toBe(0)
  expect(bestEarly({ shots: 5, rate: 5, heat: 0.95 })).toBeGreaterThan(0)
})
