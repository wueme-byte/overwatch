import { apiFetch } from './base'

// Недельные линии флора всех коллекций (api.py /collections/trends): {имя: [флор, ...]}.
// Не загрузились — карточки просто без линий.
export async function fetchTrends() {
  try {
    const res = await apiFetch(`/collections/trends`)
    return res.ok ? await res.json() : {}
  } catch {
    return {}
  }
}

export async function fetchCollections() {
  const res = await apiFetch(`/collections`)
  if (!res.ok) throw new Error('Failed to load collections')
  return res.json() // [{ name, address, image }]
}
