import { describe, expect, it } from 'vitest'
import { nextLots, placeByPrice } from './reorder'

const lot = (a, p) => ({ nft_address: a, price_ton: String(p) })
const living = () => true

describe('placeByPrice', () => {
  const list = [lot('a', 1), lot('b', 2), lot('c', 3), lot('d', 4)]

  it('подорожавшая встаёт перед первой карточкой дороже себя', () => {
    const items = list.map(x => (x.nft_address === 'a' ? lot('a', 3.5) : x))
    expect(placeByPrice(items, 'a', living, { hasPrev: false, nextPrice: null }).items.map(x => x.nft_address))
      .toEqual(['b', 'c', 'a', 'd'])
  })

  it('на своём месте — тот же массив (лишней перерисовки нет)', () => {
    expect(placeByPrice(list, 'b', living, { hasPrev: false, nextPrice: null }).items).toBe(list)
  })

  it('дешевле первой при предыдущей странице или дороже следующего лота — уходит', () => {
    const cheap = list.map(x => (x.nft_address === 'c' ? lot('c', 0.5) : x))
    expect(placeByPrice(cheap, 'c', living, { hasPrev: true, nextPrice: null })).toEqual({ leave: true })
    const dear = list.map(x => (x.nft_address === 'b' ? lot('b', 9) : x))
    expect(placeByPrice(dear, 'b', living, { hasPrev: false, nextPrice: 5 })).toEqual({ leave: true })
  })
})

describe('nextLots', () => {
  it('следующие по цене, которых нет на экране и не дешевле последней', () => {
    const pool = [lot('a', 1), lot('x', 2.5), lot('y', 5), lot('z', 6)]
    const shown = [lot('a', 1), lot('b', 3)]
    expect(nextLots(pool, shown, living, 2).map(x => x.nft_address)).toEqual(['y', 'z'])
  })
})
