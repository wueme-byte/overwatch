import { TOOLS } from './tools'

// Слежка одной строкой (12.12.2026): инструмент слежки и её условие словами — для строки
// слежки (WatchRow) в Equipment и Portfolio.

export const toolOf = w => TOOLS.find(t => t.id === (w.tool || 'sniper')) || TOOLS.find(t => t.id === 'sniper')

export const fmt = n => String(Math.round(n * 100) / 100)

function listText(arr, any) {
  if (!arr.length) return any
  return arr.length <= 2 ? arr.join(', ') : `${arr.length} ${any.split(' ')[1]}s`
}

const DIP_WINDOWS = { 900: '15 min', 3600: '1 hour', 86400: '24 hours' }

function rarityText(p) {
  if (p.auto) return 'rarest tiers < 3%'
  if (p.rarities) return p.rarities.length <= 3 ? p.rarities.join(', ') : `${p.rarities.length} rarities`
  return p.crafted ? 'crafted models' : `rarity ≤ ${p.rarity_max ?? 1}%`
}

function priceText(w) {
  if (w.mode === 'price') return `≤ ${fmt(w.price)} GRAM`
  return w.mode === 'cheaper' && w.price ? `under ${fmt(w.price)} GRAM` : 'any new lot'
}

// инструмент → условие словами (w — слежка, p — её настройки)
const LINES = {
  target: (w, p) => {
    const events = p.events || []
    return `${(p.name || '').replace(/^.* (#\d+)$/, '$1')} · ${events.length >= 5 ? 'every move' : events.join(', ')}`
      + (p.under ? ` · cuts under ${fmt(p.under)} GRAM` : '')
  },
  model: (w, p) => p.by === 'backdrop'
    ? `${listText(w.backdrops || [], 'any backdrop')} · ${p.under ?? 10}%+ under others on it`
    : `${listText(w.models || [], 'any model')} · ${p.under ?? 10}%+ under its model floor`,
  black: (w, p) => `${w.backdrops.join(', ')} · ${p.under ?? 15}%+ under other blacks`,
  rares: (w, p) => `${rarityText(p)} · ≤ floor +${p.over ?? 30}%`,
  numbers: (w, p) => `${(p.patterns || []).join(', ')} · ≤ ${fmt(p.max_price ?? 0)} GRAM`,
  dip: (w, p) => `floor drops ${p.drop ?? 10}% within ${DIP_WINDOWS[p.window] || '1 hour'}`,
  arb: (w, p) => `buy on ${listText(w.markets, 'any market')} · +${p.gap ?? 8}% after fees${p.min_price ? ` · from ${p.min_price} GRAM` : ''}`,
}
const searchLine = w => `${listText(w.models, 'any model')} · ${listText(w.backdrops, 'any backdrop')} · ${priceText(w)}`

export const watchLine = w => (LINES[w.tool] || searchLine)(w, w.params || {})
