import { expect, test } from 'vitest'
import { dropDigit, typeNumber } from './typeNumber'

test('digits are typed like on a cash machine', () => {
  expect([4, 5, 1, 3, 7, 0].reduce((v, d) => typeNumber(v, d, 999999), 0)).toBe(451370)
  expect(typeNumber(451370, 1, 999999)).toBe(451370)            // седьмая цифра не влезает
  expect(typeNumber(7, '000', 5000)).toBe(7)                    // больше тиража
  expect(typeNumber(5, '00', 999999)).toBe(500)
  expect(typeNumber(0, 0, 999999)).toBe(0)
  expect(typeNumber(451370, 7, 999999, true)).toBe(7)           // новый номер вместо старого
  expect(dropDigit(77)).toBe(7)
  expect(dropDigit(7)).toBe(0)
})
