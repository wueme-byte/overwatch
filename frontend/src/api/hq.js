import { apiFetch } from './base'

// Штаб — подарки из профиля пользователя (hq.py на сервере).
// Кто это, сервер узнаёт по initData с подписью Telegram.
// Ошибка несёт status: 401/403 — штаб этому пользователю пока не открыт (бета).
//
// Главная спрашивает штаб сразу при открытии: ответ 200 — показать вход с отпечатком.
// Тот же ответ запоминаем, и экран штаба открывается без ожидания.
let pending = null
let loadedAt = 0
const FRESH_MS = 60_000

export function fetchHq({ fresh = false } = {}) {
  // разработка: ?demo=50 — выдуманный инвентарь (pages/hq/demo.js); в сборку не попадает
  if (import.meta.env.DEV) {
    const demo = Number(new URLSearchParams(window.location.search).get('demo'))
    if (demo) return import('../pages/hq/demo.js').then(m => m.demoHq(demo))
  }
  if (pending && !fresh && Date.now() - loadedAt < FRESH_MS) return pending
  loadedAt = Date.now()
  const init_data = window.Telegram?.WebApp?.initData || null
  pending = apiFetch(`/hq`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data }),
  }).then(res => {
    if (!res.ok) {
      const err = new Error('Failed to load HQ')
      err.status = res.status
      throw err
    }
    return res.json() // { gifts: [...], regular, total_ton, change: {pct, days} | null }
  })
  pending.catch(() => { pending = null })   // сбой не запоминаем — следующий раз спросим заново
  return pending
}

// Кто открыл приложение — из Telegram (без проверки: только для подписи на экране)
export function tgAgent() {
  const u = window.Telegram?.WebApp?.initDataUnsafe?.user
  const name = u?.username || u?.first_name || ''
  return {
    letter: name ? name[0].toUpperCase() : '',
    username: u?.username ? `@${u.username}` : (u?.first_name || ''),
  }
}

// Поделиться портфелем (14.12.2026): сервер рисует карточку и готовит сообщение Telegram
// (routes/portfolio.share) → id для WebApp.shareMessage. Ошибка несёт status (429 — слишком часто).
export async function prepareShare() {
  const init_data = window.Telegram?.WebApp?.initData || null
  const res = await apiFetch(`/hq/share`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data }),
  })
  if (!res.ok) {
    const err = new Error('Share failed')
    err.status = res.status
    throw err
  }
  return (await res.json()).id
}
