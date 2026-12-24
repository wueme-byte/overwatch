// Небольшие настройки человека — в облаке Telegram (13.12.2026, п.12 списка улучшений).
// Как сохранённый поиск (api/savedSearch.js): копия в localStorage, чтобы экран открывался сразу,
// и та же копия в WebApp.CloudStorage — одна на все устройства человека, наш сервер не участвует.
// При запуске (main.jsx) облачная копия, если она новее, переписывается в localStorage.
// Первое использование — Equipment: какие инструменты включены и их настройки.

import { trackVisit } from '../api/visit'

const CLOUD_MAX = 4000      // предел значения в CloudStorage — 4096 символов

const cloud = () => {
  const tg = window.Telegram?.WebApp
  try { return tg?.isVersionAtLeast?.('6.9') ? tg.CloudStorage : null } catch { return null }
}
// в имени ключа CloudStorage можно только латиницу, цифры, _ и -
const cloudKey = key => key.replace(/[^A-Za-z0-9_-]/g, '_')
const stampKey = key => `${key}:t`

export function loadPref(key, fallback) {
  try {
    const v = JSON.parse(localStorage.getItem(key))
    return v ?? fallback
  } catch { return fallback }
}

export function savePref(key, value) {
  const t = Date.now()
  try {
    localStorage.setItem(key, JSON.stringify(value))
    localStorage.setItem(stampKey(key), String(t))
  } catch { /* приватный режим */ }
  const text = JSON.stringify({ t, v: value })
  if (text.length > CLOUD_MAX) return trouble('cloud_full')      // не влезает — останется только на этом устройстве
  try { cloud()?.setItem(cloudKey(key), text, err => { if (err) trouble('cloud_failed') }) } catch { /* старый Telegram */ }
}

// настройки не сохранились в облако — говорим серверу, в журнал (routes/visits.py); раз за запуск
const told = new Set()
function trouble(what) {
  if (told.has(what)) return
  told.add(what)
  trackVisit('trouble', what)
}

/** При запуске: облачные копии новее — берём их (настройки с другого устройства). */
export function syncPrefsFromCloud(keys) {
  const c = cloud()
  if (!c) return
  for (const key of keys) {
    try {
      c.getItem(cloudKey(key), (err, text) => {
        if (err || !text) return
        try {
          const remote = JSON.parse(text)
          const local = Number(localStorage.getItem(stampKey(key)) || 0)
          if (remote && 'v' in remote && (remote.t || 0) > local) {
            localStorage.setItem(key, JSON.stringify(remote.v))
            localStorage.setItem(stampKey(key), String(remote.t))
          }
        } catch { /* битое — оставляем своё */ }
      })
    } catch { /* старый Telegram */ }
  }
}
