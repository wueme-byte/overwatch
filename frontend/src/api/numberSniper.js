import { apiFetch, BASE } from './base'

// Number Sniper (23.12.2026, routes/number_sniper.py). Подарки и звёзды тратит только startLiveHunt.
// Ошибка несёт status и code: 403 — раздел ещё не открыт этому человеку, 503 — Telegram или снайпер
// не отвечают, 409 — busy (охота уже идёт), gone (номер прошёл), not_open,
// full (мест нет); у настоящей охоты ещё taken, rights, few_gifts, price, stars.
async function post(path, extra = {}) {
  const res = await apiFetch(`/number-sniper/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data: window.Telegram?.WebApp?.initData || null, ...extra }),
  })
  if (!res.ok) {
    const err = Object.assign(new Error('Number Sniper error'), { status: res.status })
    try { err.code = (await res.json()).detail } catch { /* не JSON */ }
    throw err
  }
  return res.json()
}

export const numberSniperMe = () => post('me')     // { connected, can_view, stars, gifts, live, hunt, caught, fresh: только что открытые коллекции }
export const giftNumbers = gift_id => post('numbers', { gift_id })                 // { now, total, rate }
export const watchGift = gift_id => post('watch', { gift_id })                     // { now, rate, live }
export const numberPlan = (gift_id, number) => post('plan', { gift_id, number })   // { now, price, chances, live: null | { allowed, stars, count } }
export const startHunt = (gift_id, number, shots) => post('start', { gift_id, number, shots })
// НАСТОЯЩАЯ охота: price — цена за подарок, которую человек видел и подтвердил
export const startLiveHunt = (gift_id, number, shots, price) => post('start-live', { gift_id, number, shots, price })
export const currentHunt = () => post('hunt')      // { hunt, alive }
export const stopHunt = () => post('stop')
export const dismissHunt = () => post('dismiss')

// ALERT: бот зовёт, подарок человек улучшает сам. Ошибки: taken, many (своих уже 5), gone, no_chat (бот не может писать)
export const alertPlan = (gift_id, number) => post('alert/plan', { gift_id, number })          // { now, left, rate, price, chance: good | fair | low }
export const startAlert = (gift_id, number, lang) => post('alert/start', { gift_id, number, lang })
export const listAlerts = () => post('alert/list')         // { items: [{ id, title, number, now, left, status, got, rate… }], alive }
export const closeAlert = id => post('alert/close', { id })

export const giftArt = id => `${BASE}/number-sniper/art/${id}`
// у открытых коллекций есть настоящие улучшенные подарки — берём картинку одного из них;
// номер бывает сожжён, поэтому несколько на выбор
export const liveArt = (slug, number) => [number, number - 1, number - 2, 1, 2, 3].filter(n => n > 0)
  .map(n => `https://nft.fragment.com/gift/${slug.toLowerCase()}-${n}.medium.jpg`)
