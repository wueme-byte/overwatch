import { beforeEach, expect, test, vi } from 'vitest'

const me = vi.fn()
vi.mock('../../api/numberSniper', () => ({ numberSniperMe: () => me() }))
vi.mock('../../api/strike', () => ({ strikeList: vi.fn() }))
vi.mock('../../api/watches', () => ({ canWatch: () => false, listWatches: vi.fn() }))

let p
beforeEach(async () => { vi.resetModules(); me.mockReset(); p = await import('./preload') })

test('главная и экран спрашивают сервер один раз', async () => {
  me.mockResolvedValue({ stars: 5 })
  expect(p.known('numbers')).toBeUndefined()
  await Promise.all([p.loadSoon('numbers'), p.loadSoon('numbers')])
  await p.loadSoon('numbers')
  expect(me).toHaveBeenCalledTimes(1)
  expect(p.known('numbers')).toEqual({ stars: 5 })
})

test('сервер молчит — остаётся прежнее, закрыто — null', async () => {
  me.mockResolvedValueOnce({ stars: 5 }).mockRejectedValueOnce({ status: 503 }).mockRejectedValueOnce({ status: 403 })
  await p.load('numbers')
  expect(await p.load('numbers')).toEqual({ stars: 5 })
  expect(await p.load('numbers')).toBeNull()
})

test('первый раз не ответил — null, и в следующий раз спросим снова', async () => {
  me.mockRejectedValueOnce({ status: 503 }).mockResolvedValueOnce({ stars: 1 })
  expect(await p.loadSoon('numbers')).toBeNull()
  expect(await p.loadSoon('numbers')).toEqual({ stars: 1 })
})
