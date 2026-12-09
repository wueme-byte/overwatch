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
