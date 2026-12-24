import { BASE, apiFetch } from './base'

export async function fetchListings({ collection, model, backdrop, minTon, maxTon, page = 1, pageSize = 20, after = null }) {
  const params = new URLSearchParams({ collection, page, page_size: pageSize })
  // model/backdrop: строка или массив (мультивыбор) → ?model=A&model=B
  for (const m of [].concat(model ?? []))    params.append('model', m)
  for (const b of [].concat(backdrop ?? [])) params.append('backdrop', b)
  if (minTon)   params.append('min_ton', minTon)
  if (maxTon)   params.append('max_ton', maxTon)
  if (after)    params.append('after', after)      // только лоты после этой карточки: { total, items, rest }

  const res = await apiFetch(`/listings?${params}`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Unknown error' }))
    throw new Error(err.detail ?? 'Request failed')
  }
  return res.json() // { total, page, page_size, items }
}

// То же самое, но одинаковые запросы в течение SHARED_MS отдают один общий ответ.
// Для живого списка: добор снизу и «какой лот следующий» после смены цены спрашивают
// одно и то же почти одновременно — незачем качать и разбирать это несколько раз.
const SHARED_MS = 3000
const shared = new Map()   // ключ параметров → { at, promise }
export function fetchListingsShared(params) {
  const key = JSON.stringify(params)
  const hit = shared.get(key)
  if (hit && Date.now() - hit.at < SHARED_MS) return hit.promise
  const promise = fetchListings(params)
  promise.catch(() => shared.delete(key))
  shared.set(key, { at: Date.now(), promise })
  for (const [k, v] of shared) if (Date.now() - v.at >= SHARED_MS) shared.delete(k)
  return promise
}

// Редкость моделей { "Hue Jester": "3%" }; первый раз собирается несколько секунд
export async function fetchRarity(collection) {
  const res = await apiFetch(`/rarity?${new URLSearchParams({ collection })}`)
  if (!res.ok) return {}
  return res.json()
}

// Живые новости карточек на экране:
//   status — { адрес: "burned" | "sold" | "gone" } — только пропавшие;
//   prices — { адрес: новая цена } — у кого цена сменилась.
// checkNow — адреса, по которым только что нажали глазик: сервер спросит t.me сразу
// extra (этап 3, 15.12.2026): { models, backdrops, since } — фильтры экрана и время прошлого ответа
// сервера: в ответе тогда и новые лоты Portals для этого экрана (new) и время сервера (now)
export async function checkLive(collection, items, checkNow = [], extra = {}) {
  const res = await apiFetch(`/listings/live`, {
    timeout: 15_000,   // опрос раз в 6 с: подвисший ответ не держим дольше
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      collection,
      items: items.map(x => ({ address: x.nft_address, name: x.name, price_ton: x.price_ton, model: x.model || null })),
      check_now: checkNow,
      models: extra.models || [],
      backdrops: extra.backdrops || [],
      since: extra.since || 0,
    }),
  })
  if (!res.ok) return { status: {}, prices: {}, new: [], now: 0 }
  const data = await res.json()
  return { status: data.status || {}, prices: data.prices || {}, new: data.new || [], now: data.now || 0 }
}

// Одна картинка со всеми моделями коллекции (сервер собирает её сам, первый раз — в фоне):
// { ready: true, url, tile, cols, rows, models: { модель: клетка }, missing: [...] } | { ready: false }
export async function fetchModelSprite(collection) {
  const res = await apiFetch(`/models/sprite?${new URLSearchParams({ collection })}`)
  if (!res.ok) return { ready: false }
  const data = await res.json()
  return data.ready ? { ...data, url: `${BASE}${data.url}` } : data
}

// Крупная картинка одной модели (256 px) — для карточки «под пальцем» в радаре моделей
export function modelImageUrl(collection, model) {
  return `${BASE}/models/image?${new URLSearchParams({ collection, model })}`
}
