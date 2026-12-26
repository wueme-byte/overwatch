import { apiFetch } from './base'

// Strike — автовыкуп с баланса Vault (21.12.2026, routes/vault.py → кассир vault/cashier.py).
// Цены — нано-GRAM (целые). Ошибка несёт status и code (403 — Strike этому человеку ещё не открыт).
async function post(path, extra = {}) {
  const init_data = window.Telegram?.WebApp?.initData || null
  const res = await apiFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data, ...extra }),
  })
  if (!res.ok) {
    const err = new Error('Strike error')
    err.status = res.status
    try { err.code = (await res.json()).detail } catch { /* не JSON */ }
    throw err
  }
  return res.json()   // { strikes, shots, balance, delivery_fee, markets, paused, id? }
}

export const strikeList = () => post('/strike/list')
export const strikeAdd = s => post('/strike/add', s)
export const strikeDelete = id => post('/strike/delete', { id })
export const strikeActive = (id, active) => post('/strike/active', { id, active })
