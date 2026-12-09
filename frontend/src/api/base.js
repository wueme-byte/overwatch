// Адрес сервера и общий запрос к нему — одно место на все api/*.js (аудит, шаг 4).
// Сборка берёт адрес из .env.production, локальная разработка — из .env.local.
export const BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8001'

// Дольше этого ждать незачем: сеть пропала, сервер завис. Холодная коллекция
// (первый раз за 5 минут) собирается до ~20 с, поэтому запас с головой.
const TIMEOUT_MS = 30_000

// fetch с таймаутом: без него при плохой сети запрос висел вечно, и спиннер не уходил.
// По таймауту — обычная ошибка, её ловит тот же catch, что и сбой сети.
// AbortController + setTimeout, а не AbortSignal.timeout: тот есть только с Safari 16.
export async function apiFetch(path, { timeout = TIMEOUT_MS, ...init } = {}) {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeout)
  try {
    return await fetch(`${BASE}${path}`, { ...init, signal: ctrl.signal })
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('Server is not responding')
    throw e
  } finally {
    clearTimeout(timer)
  }
}
