import { expect, test } from 'vitest'
import { justBought, wanted } from './orders'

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
