import { apiFetch } from './base'

// Vault — кошелёк Overwatch (20.12.2026, routes/vault.py → кассир vault/cashier.py).
// Суммы — целые нано-GRAM (1 GRAM = 1e9), строкой не храним: BigInt не нужен до 9e6 GRAM.
// Ошибка несёт status и code (403 — Vault этому человеку ещё не открыт; not_enough, amount, …).
async function post(path, extra = {}) {
  const init_data = window.Telegram?.WebApp?.initData || null
  const res = await apiFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data, ...extra }),
  })
  if (!res.ok) {
    const err = new Error('Vault error')
    err.status = res.status
    try { err.code = (await res.json()).detail } catch { /* не JSON */ }
    throw err
  }
  return res.json()   // { code, wallet, balance, history, treasury, payload, fee, min, max, paused }
}

export const vaultMe = () => post('/vault/me')
export const vaultWallet = address => post('/vault/wallet', { address })
export const vaultWithdraw = (amount, to) => post('/vault/withdraw', { amount, to })

export const NANO = 1e9
export const gram = nano => (nano / NANO).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
