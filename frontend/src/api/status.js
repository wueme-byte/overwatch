import { apiFetch } from './base'

// Экран состояния сервера (routes/status.py) — только владельцу, по подписи Telegram.
export async function fetchStatus() {
  const res = await apiFetch('/status', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data: window.Telegram?.WebApp?.initData || null }),
    timeout: 10_000,
  })
  if (!res.ok) {
    const err = new Error(`status ${res.status}`)
    err.status = res.status
    throw err
  }
  return res.json()
}
