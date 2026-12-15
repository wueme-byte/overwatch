import { apiFetch } from './base'

// Счётчик посетителей: event 'open' (открыл приложение), 'collection' (открыл коллекцию; collection — её имя),
// с 15.12 — 'page' (portfolio | equipment | themes | alert), 'tool' (id инструмента), 'trade' (buy | sell);
// для них второе поле — что именно (сервер проверяет по списку).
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

// «Я тут» (15.12.2026): открытое приложение раз в ~30 с говорит серверу, на каком оно экране —
// на «Пульте» владельца видно, сколько людей сейчас в Overwatch (сервер: presence.py, POST /here).
export function pingHere(screen, detail) {
  try {
    const init_data = window.Telegram?.WebApp?.initData || null
    apiFetch(`/here`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ screen, detail: detail || null, init_data }),
      keepalive: true,
    }).catch(() => {})
  } catch { /* не должно ломать приложение */ }
}
