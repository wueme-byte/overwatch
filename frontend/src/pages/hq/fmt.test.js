import { describe, expect, it } from 'vitest'
import { collectionSlices, fmtTon, fmtUsd, giftColor, thumb } from './fmt'

describe('fmt', () => {
  it('доллары коротко', () => {
    expect(fmtUsd(231.4)).toBe('$231')
    expect(fmtUsd(8500)).toBe('$8.5K')
    expect(fmtUsd(1_200_000)).toBe('$1.2M')
  })

  it('TON', () => {
    expect(fmtTon(null)).toBe('—')
    expect(fmtTon(5.25)).toBe('5.3')
    expect(fmtTon(150.4)).toBe('150')
    expect(fmtTon(12345.6)).toBe('12,346')
  })

  it('коллекции: сумма, количество, самый дорогой, дорогие первыми', () => {
    const gifts = [
      { collection: 'Pepe', floor_ton: 10 }, { collection: 'Pepe', floor_ton: 30 },
      { collection: 'Cap', floor_ton: 50 }, { title: 'Bear' },
    ]
    const s = collectionSlices(gifts)
    expect(s.map(x => [x.key, x.value, x.count])).toEqual([['Cap', 50, 1], ['Pepe', 40, 2], ['Bear', 0, 1]])
    expect(s[1].top.floor_ton).toBe(30)
  })

  it('тёмный фон — цвет из палитры, светлый — свой', () => {
    expect(giftColor({ center: '#ffcc00' }, 0)).toBe('#ffcc00')
    expect(giftColor({ center: '#0a0a0a' }, 0)).not.toBe('#0a0a0a')
    expect(giftColor({}, 1)).toBe(giftColor({}, 9))
  })

  it('маленькая картинка', () => {
    expect(thumb('https://x/a.medium.jpg')).toBe('https://x/a.small.jpg')
    expect(thumb(null)).toBe(null)
  })
})
