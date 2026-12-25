import { apiFetch } from './base'

// История продаж модели, фона или модели на фоне, новые первыми: [{ n, p, m, t, model, bg }]
export async function fetchSales({ collection, model, backdrop }) {
  const params = new URLSearchParams({ collection })
  if (model) params.append('model', model)
  if (backdrop) params.append('backdrop', backdrop)
  const res = await apiFetch(`/sales?${params}`)
  if (!res.ok) throw new Error(String(res.status))
  return (await res.json()).items
}
