import { expect, test } from 'vitest'
import { closest, missText } from './landing'

test('the number that flies into the eye is the target or our nearest one', () => {
  expect(closest(77, [75, 76, 77, 78])).toBe(77)
  expect(closest(77, [70, 79, 90])).toBe(79)
  expect(closest(77, [])).toBe(null)
  expect(missText(77, [78, 80])).toContain('just 1 away')
  expect(missText(77, [90])).toBe('Missed. Your closest was #90.')
  expect(missText(77, [])).toContain('faster')
})
