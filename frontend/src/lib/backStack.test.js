import { expect, test, vi } from 'vitest'
import { BackStack, POPUP, SCREEN, SHEET } from './backStack'

test('закрывается верхнее, а не то, что добавилось последним', () => {
  let t = 0
  const shown = vi.fn(), s = new BackStack(shown, () => t), log = []
  const offSheet = s.add(() => log.push('лист'), SHEET)      // лист сообщил о себе раньше экрана
  const offScreen = s.add(() => log.push('экран'), SCREEN)
  const offPopup = s.add(() => log.push('окно'), POPUP)
  s.press(); offPopup(); t += 1000
  s.press(); offSheet(); t += 1000
  s.press()
  expect(log).toEqual(['окно', 'лист', 'экран'])
  expect(shown).toHaveBeenLastCalledWith(true)
  offScreen()
  expect(shown).toHaveBeenLastCalledWith(false)
})

test('быстрое второе нажатие не закрывает лишнее, пустой стек молчит', () => {
  let t = 0
  const s = new BackStack(() => {}, () => t), close = vi.fn()
  s.press(); t += 1000
  s.add(close, SCREEN)
  s.press(); t += 200; s.press()
  expect(close).toHaveBeenCalledTimes(1)
})
