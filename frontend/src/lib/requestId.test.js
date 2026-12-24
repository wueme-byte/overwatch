import { expect, test } from 'vitest'
import { requestId } from './requestId'

test('повтор того же — тот же номер, другая просьба — новый', () => {
  const ref = { current: null }
  const a = requestId(ref, 5)
  expect(requestId(ref, 5)).toBe(a)
  expect(requestId(ref, 6)).not.toBe(a)
  expect(a.length).toBeLessThanOrEqual(64)
})
