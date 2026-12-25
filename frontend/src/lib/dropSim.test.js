import { expect, test } from 'vitest'
import { arm, LAST, newDrop, tick } from './dropSim'

const random = (seed = 11) => () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647 }
const AIM = { target: 77, shots: 4, early: 3, rate: 5, heat: 0.95 }

test('numbers go one by one, then a shot, then the verdict', () => {
  const s = newDrop(), rnd = random(), seen = []
  let last = 0
  expect(arm(s, AIM)).toBe(true)
  for (let i = 0; i < 4000 && !s.result; i++) {
    tick(s, 0.05, 5, rnd)
    for (const l of s.lines) if (l.id > last) { seen.push(l); last = l.id }
  }
  const numbers = seen.filter(l => l.n).map(l => l.n)
  expect(numbers).toEqual(numbers.map((_, i) => numbers[0] + i))
  const shot = seen.findIndex(l => l.kind === 'shot')
  expect(seen[shot - 1].n).toBe(73)
  expect(s.result.mine).toHaveLength(4)
  expect(seen.filter(l => ['mine', 'hit'].includes(l.kind)).map(l => l.n)).toEqual(s.result.mine)
  expect(seen.at(-1).kind).toBe(s.result.hit ? 'won' : 'fail')
  expect(s.aim).toBe(null)
})

test('any number can be hunted: far and passed ones are fast-forwarded', () => {
  for (const [n, target] of [[0, 451370], [500, 77], [76, 77], [0, 2], [10, LAST]]) {
    const s = { ...newDrop(), n }, rnd = random(target)
    expect(arm(s, { ...AIM, target })).toBe(true)
    expect(target - s.n).toBeLessThan(45)
    for (let i = 0; i < 4000 && !s.result; i++) tick(s, 0.05, 5, rnd)
    expect(s.result.target).toBe(target)
  }
  const s = { ...newDrop(), n: 60 }
  expect(arm(s, AIM)).toBe(true)
  expect(s.n).toBe(60)                                       // и так близко — не перематываем
  expect(arm(s, { ...AIM, target: 200 })).toBe(false)        // уже целимся
  expect(arm(newDrop(), { ...AIM, target: 1 })).toBe(false)
})

test('the drop starts over, speed is kept, memory is bounded', () => {
  const s = { ...newDrop(), n: LAST }
  tick(s, 0.001, 5, random())
  expect(s.n).toBeLessThan(5)
  expect(s.lines[0].text).toBe('new drop')
  const t = newDrop(), rnd = random(3)
  for (let i = 0; i < 2000; i++) tick(t, 0.05, 5, rnd)
  expect(Math.abs(t.n - 500)).toBeLessThan(80)
  expect(t.lines.length).toBeLessThanOrEqual(60)
})
