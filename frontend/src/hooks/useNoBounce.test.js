import { expect, test } from 'vitest'
import { pastEdge } from './useNoBounce'

const at = scrollTop => ({ scrollTop, clientHeight: 700, scrollHeight: 740 })

test('у края не тянется, внутри прокручивается', () => {
  expect(pastEdge(at(0), 0, 12)).toBe(true)          // наверху вниз
  expect(pastEdge(at(0), 0, -12)).toBe(false)        // наверху вверх — обычная прокрутка
  expect(pastEdge(at(40), 0, -12)).toBe(true)        // внизу вверх
  expect(pastEdge(at(39.4), 0, -12)).toBe(true)
  expect(pastEdge(at(20), 0, 12)).toBe(false)
})

test('всё влезло — не едет никуда, вбок не мешаем', () => {
  const fits = { scrollTop: 0, clientHeight: 700, scrollHeight: 700 }
  expect(pastEdge(fits, 0, 12) && pastEdge(fits, 0, -12)).toBe(true)
  expect(pastEdge(fits, 30, 12)).toBe(false)
})
