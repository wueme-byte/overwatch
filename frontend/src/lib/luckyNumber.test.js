import { expect, test } from 'vitest'
import { luckOf } from './luckyNumber'

test('a number gets a name only for a real reason', () => {
  const names = { 7: 'Single digit', 77: 'Same digits', 500: 'Round', 451000: 'Round', 345: 'In a row', 12321: 'Mirror', 17775: 'Lucky 777', 451400: null, 42: null }
  for (const [n, name] of Object.entries(names)) expect(luckOf(+n)).toBe(name)
})
