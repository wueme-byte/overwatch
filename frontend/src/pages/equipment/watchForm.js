// Настройки слежки → значения шторки настроек (ToolConfig) для «EDIT» (14.12.2026).
// Сервер хранит настройки по-своему (routes/watches._tool_params: under 10, window 3600…),
// шторка — как кнопки на экране ('10%', '1 hour'…).
const WINDOWS = { 900: '15 min', 3600: '1 hour', 86400: '24 hours' }
const MIN_PRICE = { 0: 'Any', 5: '5 TON', 20: '20 TON' }
const pct = v => `${v}%`

export function formOfWatch(w) {
  const p = w.params || {}
  const v = { collection: w.collection, models: w.models || [], backdrops: w.backdrops || [], markets: w.markets }
  for (const k of ['under', 'over', 'gap', 'drop']) if (p[k] != null) v[k] = pct(p[k])
  if (p.window != null) v.window = WINDOWS[p.window] || '1 hour'
  if (p.min_price != null) v.minPrice = MIN_PRICE[p.min_price] || 'Any'
  if (p.patterns) v.patterns = p.patterns
  if (p.max_price != null) v.maxPrice = String(p.max_price)
  if (w.tool === 'model') v.by = p.by || 'model'
  if (w.tool === 'rares') v.rarest = true
  return v
}
