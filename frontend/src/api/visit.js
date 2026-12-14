import { apiFetch } from './base'

// Счётчик посетителей: event 'open' (открыл приложение) или 'collection' (открыл коллекцию).
// Тихо: никаких ошибок пользователю, если сервер не ответил.
export function trackVisit(event, collection) {
  try {
    // initData подписана Telegram — сервер проверит подпись и только тогда поверит, кто это
    const init_data = window.Telegram?.WebApp?.initData || null
    apiFetch(`/visit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ event, collection: collection ?? null, init_data }),
      keepalive: true,
    }).catch(() => {})
  } catch { /* статистика не должна ломать приложение */ }
}

// Переход к покупке (14.12.2026): нажали на лот — отметка «привели покупателя на этот маркет»
// (сервер: clicks.py). Ссылка открывается как обычно, отметка уходит тихо и не задерживает её.
export function trackClick(market, collection) {
  try {
    const init_data = window.Telegram?.WebApp?.initData || null
    apiFetch(`/click`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ market: String(market || '').slice(0, 20), collection: String(collection || '').slice(0, 100), init_data }),
      keepalive: true,
    }).catch(() => {})
  } catch { /* статистика не должна ломать приложение */ }
}
