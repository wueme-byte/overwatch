import { TOOLS } from './tools'

// Слежка одной строкой (12.12.2026): инструмент слежки и её условие словами — для строки
// слежки (WatchRow) в Equipment и Portfolio.

export const toolOf = w => TOOLS.find(t => t.id === (w.tool || 'sniper')) || TOOLS.find(t => t.id === 'sniper')

export const fmt = n => String(Math.round(n * 100) / 100)
const listText = (arr, any) => !arr.length ? any
  : arr.length <= 2 ? arr.join(', ') : `${arr.length} ${any.split(' ')[1]}s`

export function watchLine(w) {
  if (w.tool === 'target') {
    const p = w.params || {}
    const what = (p.events || []).length >= 5 ? 'every move' : (p.events || []).join(', ')
    return `${(p.name || '').replace(/^.* (#\d+)$/, '$1')} · ${what}${p.under ? ` · cuts under ${fmt(p.under)} TON` : ''}`
  }
  if (w.tool === 'model') {
    return `${listText(w.models || [], 'any model')} · ${w.params?.under ?? 10}%+ under its model floor`
  }
  if (w.tool === 'black') return `${w.backdrops.join(', ')} · ${w.params?.under ?? 15}%+ under other blacks`
  if (w.tool === 'rares' && w.params?.auto) return `rarest tiers < 3% · ≤ floor +${w.params?.over ?? 30}%`
  if (w.tool === 'rares' && w.params?.rarities) {
    const r = w.params.rarities
    return `${r.length <= 3 ? r.join(', ') : `${r.length} rarities`} · ≤ floor +${w.params?.over ?? 30}%`
  }
  if (w.tool === 'rares') {
    return `${w.params?.crafted ? 'crafted models' : `rarity ≤ ${w.params?.rarity_max ?? 1}%`} · ≤ floor +${w.params?.over ?? 30}%`
  }
  if (w.tool === 'numbers') return `${(w.params?.patterns || []).join(', ')} · ≤ ${fmt(w.params?.max_price ?? 0)} TON`
  if (w.tool === 'dip') {
    const win = { 900: '15 min', 3600: '1 hour', 86400: '24 hours' }[w.params?.window] || '1 hour'
    return `floor drops ${w.params?.drop ?? 10}% within ${win}`
  }
  if (w.tool === 'arb') {
    return `buy on ${listText(w.markets, 'any market')} · +${w.params?.gap ?? 8}% after fees${w.params?.min_price ? ` · from ${w.params.min_price} TON` : ''}`
  }
  const cond = w.mode === 'price' ? `≤ ${fmt(w.price)} TON`
    : w.mode === 'cheaper' && w.price ? `under ${fmt(w.price)} TON` : 'any new lot'
  return `${listText(w.models, 'any model')} · ${listText(w.backdrops, 'any backdrop')} · ${cond}`
}
