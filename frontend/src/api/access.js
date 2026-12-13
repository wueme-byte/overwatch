import { apiFetch } from './base'

// Технические работы (routes/access.py): открыто ли приложение этому человеку.
// Сервер решает по подписи Telegram. Не ответил / ошибка — пускаем: иначе сбой сети
// закрыл бы приложение и владельцу.
// Заодно сервер говорит, владелец ли это (admin) — тогда на главной кнопка «i» (экран состояния).
let admin = false
export const isAdmin = () => admin

export async function checkAccess() {
  try {
    const res = await apiFetch('/access', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ init_data: window.Telegram?.WebApp?.initData || null }),
      timeout: 8000,
    })
    if (!res.ok) return true
    const body = await res.json()
    admin = body.admin === true
    return body.open !== false
  } catch {
    return true
  }
}
