// Расчёты для истории продаж (SalesSheet.jsx) — без вёрстки, проверяются тестами.
export const DAY = 86400
export const PERIODS = [7, 30, 90]
const ENOUGH = 8            // столько продаж хватает, чтобы увидеть картину: с этого периода и начинаем

export const within = (sales, days, now) => sales.filter(s => now - s.t <= days * DAY)

/** Самый короткий период, в котором уже есть что смотреть. */
export function startPeriod(sales, now) {
  return PERIODS.find(d => within(sales, d, now).length >= ENOUGH) ?? PERIODS.at(-1)
}

/** Значение на доле q (0…1) отсортированного по возрастанию списка. */
export function quantile(sorted, q) {
  const at = (sorted.length - 1) * q, i = Math.floor(at)
  return sorted[i] + ((sorted[i + 1] ?? sorted[i]) - sorted[i]) * (at - i)
}

/** Главное о продажах: обычная цена, сколько купили дороже этого лота, как часто берут. */
export function summary(sales, price, now) {
  const prices = sales.map(s => s.p).sort((a, b) => a - b)
  const span = Math.max(1, (now - sales.at(-1).t) / DAY)
  const perDay = sales.length / span
  const pace = perDay >= 1 ? ['day', Math.round(perDay)] : perDay * 7 >= 1 ? ['week', Math.round(perDay * 7)] : ['rare']
  return { typical: quantile(prices, 0.5), higher: prices.filter(p => p > price).length, total: prices.length, pace }
}

/** Границы цены на графике: случайная продажа за 0.5 или за 900 не сплющивает остальные. Лот виден всегда. */
export function priceRange(sales, price) {
  const p = sales.map(s => s.p).sort((a, b) => a - b)
  const q1 = quantile(p, 0.25), q3 = quantile(p, 0.75), reach = Math.max((q3 - q1) * 2, q3 * 0.05)
  const usual = p.filter(x => x >= q1 - reach && x <= q3 + reach)
  const lo = Math.min(usual[0], price), hi = Math.max(usual.at(-1), price), pad = (hi - lo || hi) * 0.1
  return [Math.max(0, lo - pad), hi + pad]
}

/** Сколько раз продан каждый подарок: один и тот же номер по кругу — повод не верить ценам. */
export function timesSold(sales) {
  const out = {}
  for (const s of sales) out[s.n] = (out[s.n] || 0) + 1
  return out
}

export function ago(t, now) {
  const s = Math.max(60, now - t)
  return s < 3600 ? ['m', Math.floor(s / 60)] : s < DAY ? ['h', Math.floor(s / 3600)] : ['d', Math.floor(s / DAY)]
}

export const money = p => (p >= 1000 ? Math.round(p).toLocaleString('en-US') : String(Math.round(p * 100) / 100))
