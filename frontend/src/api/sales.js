import { apiFetch } from './base'

// История продаж модели, фона или модели на фоне: { items: [{ n, p, m, t, model, bg }] — новые первыми,
// more — ещё едут, спроси снова с again; failed — какой-то маркет не ответил }. Сервер ждёт маркеты до wait секунд.
export async function fetchSales({ collection, model, backdrop, wait, again }) {
  const params = new URLSearchParams({ collection, wait })
  if (model) params.append('model', model)
  if (backdrop) params.append('backdrop', backdrop)
  if (again) params.append('again', '1')
  const res = await apiFetch(`/sales?${params}`)
  if (!res.ok) throw new Error(String(res.status))
  return res.json()
}
