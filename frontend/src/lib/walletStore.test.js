import { beforeEach, expect, test } from 'vitest'
import { walletStore } from './walletStore'

class Store {
  getItem(k) { return Object.hasOwn(this, k) ? this[k] : null }
  setItem(k, v) { this[k] = String(v) }
  removeItem(k) { delete this[k] }
}
beforeEach(() => { globalThis.localStorage = new Store() })

test('кошелёк одного аккаунта не виден другому на том же телефоне', async () => {
  await walletStore(1).setItem('ton-connect-storage_bridge-connection', 'мой')
  expect(await walletStore(2).getItem('ton-connect-storage_bridge-connection')).toBe(null)
  expect(await walletStore(1).getItem('ton-connect-storage_bridge-connection')).toBe('мой')
  await walletStore(2).removeItem('ton-connect-storage_bridge-connection')
  expect(await walletStore(1).getItem('ton-connect-storage_bridge-connection')).toBe('мой')
})

test('старый общий сеанс никому не достаётся, чужие ключи целы', async () => {
  localStorage.setItem('ton-connect-storage_bridge-connection', 'чей-то')
  localStorage.setItem('ow:search', 'x')
  expect(await walletStore(1).getItem('ton-connect-storage_bridge-connection')).toBe(null)
  expect(localStorage.getItem('ton-connect-storage_bridge-connection')).toBe(null)
  expect(localStorage.getItem('ow:search')).toBe('x')
})

test('память телефона закрыта — работает до закрытия приложения', async () => {
  globalThis.localStorage = { getItem() { throw new Error() }, setItem() { throw new Error() }, removeItem() { throw new Error() } }
  const s = walletStore(1)
  await s.setItem('k', 'v')
  expect(await s.getItem('k')).toBe('v')
  await s.removeItem('k')
  expect(await s.getItem('k')).toBe(null)
})
