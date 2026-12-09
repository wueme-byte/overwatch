// Числа и цвета штаба

// доллары на кольце: $231, $8.5K, $1.2M — коротко, подпись узкая
export const fmtUsd = v => {
  if (v >= 1e6) return `$${(v / 1e6).toFixed(1)}M`
  if (v >= 1e3) return `$${(v / 1e3).toFixed(1)}K`
  return `$${Math.round(v).toLocaleString('en-US')}`
}

export const fmtTon = v => {
  if (v == null) return '—'
  if (v >= 1000) return Math.round(v).toLocaleString('en-US')
  return v >= 100 ? v.toFixed(0) : v.toFixed(1)
}

// Цвет куска кольца — цвет фона подарка. Тёмные фоны (Black, Onyx…) на тёмном экране
// не видны, поэтому для них — цвет из палитры штаба по порядку.
const PALETTE = ['#34e07a', '#a78bfa', '#38bdf8', '#ffb547', '#f472b6', '#2dd4bf', '#f87171', '#facc15']

function luminance(hex) {
  const n = parseInt(hex.slice(1), 16)
  const ch = [n >> 16, (n >> 8) & 255, n & 255].map(v => {
    v /= 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
}

export function giftColor(gift, i) {
  const c = gift.center
  if (c && /^#[0-9a-f]{6}$/i.test(c) && luminance(c) > 0.12) return c
  return PALETTE[i % PALETTE.length]
}

// Кольцо — по КОЛЛЕКЦИЯМ (09.12: пять Пепе пятью кусками закрывали всю картину).
// [{key, name, value, count, top — самый дорогой подарок коллекции}], дорогие первыми.
export const colKey = g => g.collection || g.title

export function collectionSlices(gifts) {
  const by = new Map()
  for (const g of gifts) {
    const k = colKey(g)
    const s = by.get(k) || { key: k, name: g.collection || g.title, value: 0, count: 0, top: g }
    s.value += g.floor_ton || 0
    s.count += 1
    if ((g.floor_ton || 0) > (s.top.floor_ton || 0)) s.top = g
    by.set(k, s)
  }
  return [...by.values()].sort((a, b) => b.value - a.value)
}

// маленькая картинка подарка (160px, ~6 КБ вместо ~18) — для кольца, орбиты и списка:
// при сотнях подарков экономит мегабайты
export const thumb = url => (url ? url.replace('.medium.jpg', '.small.jpg') : url)
