import { expect, test } from 'vitest'
import { isWaiting, justBought, lacking, lackingFor, wanted } from './orders'

const NOW = 1_800_000_000_000
const order = (collection, x = {}) => ({ collection, active: true, bought: 0, qty: 1, expires: null, ...x })

test('the eye shows only orders that can still buy, each gift once', () => {
  const list = [order('Myth Masks'), order('Loot Bags', { active: false }), order('Toy Bears', { bought: 1 }),
    order('Snow Globes', { expires: NOW / 1000 - 1 }), order('Jelly Bunnies', { expires: NOW / 1000 + 60 }), order('Myth Masks')]
  expect(wanted(list, NOW)).toEqual(['Myth Masks', 'Jelly Bunnies'])
})

test('"got it" needs a real and fresh purchase', () => {
  const strikes = [order('Jelly Bunnies')], shot = (result, ago) => ({ gift: 'Jelly Bunny #77', result, price: 5, done_at: NOW / 1000 - ago })
  expect(justBought({ strikes, shots: [shot('bought', 30)] }, NOW)).toMatchObject({ collection: 'Jelly Bunnies', gift: 'Jelly Bunny #77' })
  expect(justBought({ strikes, shots: [shot('lost', 30)] }, NOW)).toBeNull()
  expect(justBought({ strikes, shots: [shot('bought', 3600)] }, NOW)).toBeNull()
  expect(justBought({ strikes }, NOW)).toBeNull()
})

const G = 1e9
const vault = (balance, x = {}) => ({ balance: Math.round(balance * G), at: NOW, markets: ['portals', 'mrkt'], fees: { portals: 0.6 * G, mrkt: 1.3 * G }, delivery_fee: 1.3 * G, ...x })
const buy = (x = {}) => order('Vice Cream', { max_price: 3.5 * G, markets: ['portals', 'mrkt'], ...x })

test('an order waits for GRAM only while the Vault cannot pay for a single gift', () => {
  expect(isWaiting(buy(), vault(1.6))).toBe(true)
  expect(isWaiting(buy(), vault(4.1))).toBe(false)                 // на Portals уже хватит
  expect(isWaiting(buy({ active: false }), vault(0))).toBe(false)
  expect(isWaiting(buy({ under_pct: 10, max_price: 1e6 * G }), vault(5))).toBe(false)
  expect(isWaiting(buy({ under_pct: 10, max_price: 1e6 * G }), vault(0))).toBe(true)
})

test('the missing amount covers every gift left, rounded up to a cent', () => {
  expect(lackingFor(buy(), vault(1.6))).toBe(3.2 * G)
  expect(lackingFor(buy({ qty: 3, bought: 1 }), vault(1.6))).toBe(8 * G)
  expect(lackingFor(buy({ under_pct: 10 }), vault(0))).toBeNull()
  expect(lacking(1.234 * G, 0)).toBe(1.24 * G)
  expect(lacking(1 * G, 2 * G)).toBe(0)
})
