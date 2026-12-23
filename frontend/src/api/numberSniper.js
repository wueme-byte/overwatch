import { apiFetch, BASE } from './base'

// Number Sniper (23.12.2026, routes/number_sniper.py): подключён ли бот и какие подарки готовы.
// 403 — раздел этому человеку ещё не открыт, 503 — Telegram не ответил.
export async function numberSniperMe() {
  const res = await apiFetch('/number-sniper/me', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data: window.Telegram?.WebApp?.initData || null }),
  })
  if (!res.ok) throw Object.assign(new Error('Number Sniper error'), { status: res.status })
  return res.json()   // { connected, can_view, stars, gifts: [{ id, name, count, ready, price, total }] }
}

export const giftArt = id => `${BASE}/number-sniper/art/${id}`
