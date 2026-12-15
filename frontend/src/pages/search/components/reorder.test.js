import { describe, expect, it } from 'vitest'
import { nextLots, placeByPrice, placeNew } from './reorder'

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

describe('placeNew — новый лот Portals (этап 3)', () => {
  const L = (addr, p, name = addr) => ({ nft_address: addr, price_ton: String(p), name })
  const all = () => true
  const list = [L('a', 10), L('b', 12), L('c', 14)]

  it('встаёт перед первой карточкой дороже себя', () => {
    expect(placeNew(list, L('n', 11), all, { hasPrev: false, pageSize: 15 })).toEqual({ before: 'b', pushOut: null })
    expect(placeNew(list, L('n', 9), all, { hasPrev: false, pageSize: 15 })).toEqual({ before: 'a', pushOut: null })
  })
  it('полная страница: выдавливает последнюю; дороже последней — не наш лот', () => {
    expect(placeNew(list, L('n', 11), all, { hasPrev: false, pageSize: 3 })).toEqual({ before: 'b', pushOut: 'c' })
    expect(placeNew(list, L('n', 15), all, { hasPrev: false, pageSize: 3 })).toBeNull()
  })
  it('не первая страница: дешевле её начала — не наш', () => {
    expect(placeNew(list, L('n', 9), all, { hasPrev: true, pageSize: 15 })).toBeNull()
  })
  it('дороже всех, а дальше есть лоты — не наш; последняя страница — в конец', () => {
    expect(placeNew(list, L('n', 20), all, { hasPrev: false, hasNext: true, pageSize: 15 })).toBeNull()
    expect(placeNew(list, L('n', 20), all, { hasPrev: false, hasNext: false, pageSize: 15 })).toEqual({ before: null, pushOut: null })
  })
  it('такой подарок уже на экране — пропускаем', () => {
    expect(placeNew(list, L('x', 11, 'b'), all, { hasPrev: false, pageSize: 15 })).toBeNull()
  })
  it('доигрывающие SOLD/BURN карточки не в счёт', () => {
    const living = x => x.nft_address !== 'a'
    expect(placeNew(list, L('n', 13), living, { hasPrev: true, pageSize: 15 })).toEqual({ before: 'c', pushOut: null })
    expect(placeNew(list, L('n', 11), living, { hasPrev: false, pageSize: 2 })).toEqual({ before: 'b', pushOut: 'c' })
  })
})
