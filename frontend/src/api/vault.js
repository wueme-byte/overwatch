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
  return res.json()   // { code, wallet, balance, history, treasury, payload, fee, min, max, paused, hold_until }
}

export const vaultMe = () => post('/vault/me')
// строка, которую кошелёк подпишет при подключении: вывод — только на подтверждённый кошелёк
export const vaultProof = () => post('/vault/proof').then(r => r.payload)
// Кошелёк новый, а подписи нет или она устарела (code 'proof') — Vault открыт, но выводить можно
// только на прежний кошелёк (v.wallet), пока человек не подключит новый заново
export const vaultWallet = (address, proof) => post('/vault/wallet', { address, proof })
  .catch(e => { if (e.code === 'proof' || e.code === 'expired') return vaultMe(); throw e })
// rid — номер запроса: пропала связь, человек нажал ещё раз — вывод всё равно один
export const vaultWithdraw = (amount, to, rid) => post('/vault/withdraw', { amount, to, rid })

export const NANO = 1e9
export const gram = nano => (nano / NANO).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
