import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import useSheetDrag from '../../../hooks/useSheetDrag'
import { sendToTreasury, disconnectWallet } from '../../../lib/ton'
import { vaultMe, vaultWithdraw, gram, NANO } from '../../../api/vault'

/* Vault — кошелёк Overwatch (20.12.2026, макет «1 · Vault» на холсте кошелька).
   Баланс, пополнение (перевод из своего кошелька на казну с личным кодом), вывод на
   подключённый кошелёк, история. Пока шторка открыта — баланс обновляется раз в 5 с,
   чтобы пополнение было видно сразу, как сеть его подтвердит. */
const QUICK = [10, 50, 100, 500]

function short(a) {
  return a && a.length > 10 ? `${a.slice(0, 4)}…${a.slice(-4)}` : a || ''
}

const ERRORS = {
  not_enough: 'Not enough on your Vault balance',
  amount: 'Amount is out of range',
  paused: 'Withdrawals are paused for a moment',
  no_wallet: 'Connect your wallet first',
  wallet_changed: 'Wallet changed — reopen Vault',
}

const LABEL = { deposit: 'Top up', withdraw: 'Withdraw' }

export default function VaultSheet({ address, initial, onClose }) {
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)
  const [v, setV] = useState(initial)
  const [mode, setMode] = useState(null)          // 'in' | 'out' | null
  const [amount, setAmount] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)            // { ok, text }

  useEffect(() => {
    let alive = true
    const tick = () => vaultMe().then(x => alive && setV(x)).catch(() => {})
    const id = setInterval(tick, 5000)
    return () => { alive = false; clearInterval(id) }
  }, [])

  const nano = Math.round((parseFloat(amount.replace(',', '.')) || 0) * NANO)
  const pick = m => { setMode(mode === m ? null : m); setAmount(''); setMsg(null) }

  const topUp = async () => {
    if (nano <= 0 || busy) return
    setBusy(true); setMsg(null)
    try {
      await sendToTreasury(v.treasury, nano, v.payload)
      setMsg({ ok: true, text: 'Sent — it lands on your balance in a few seconds' })
      setAmount(''); setMode(null)
    } catch {
      setMsg({ ok: false, text: 'Cancelled in the wallet' })
    } finally { setBusy(false) }
  }

  const withdraw = async () => {
    if (nano <= 0 || busy) return
    setBusy(true); setMsg(null)
    try {
      setV(await vaultWithdraw(nano, address))
      setMsg({ ok: true, text: 'On its way to your wallet' })
      setAmount(''); setMode(null)
    } catch (e) {
      setMsg({ ok: false, text: ERRORS[e.code] || 'Something went wrong — try again' })
    } finally { setBusy(false) }
  }

  const out = mode === 'out'

  return createPortal(
    <div className="hqk">
      <button ref={backdropRef} className="hqk-bd" aria-label="Close" onClick={onClose} />
      <div ref={sheetRef} className="hqk-sheet" role="dialog" aria-label="Vault">
        <i className="hqk-grip" aria-hidden="true" />
        <div className="hqv-top">
          <b>VAULT</b>
          <small>{short(address)}</small>
        </div>

        <div className="hqv-bal">
          <span>{gram(v.balance)}</span>
          <em>GRAM</em>
        </div>

        <div className="hqv-acts">
          <button className={`hqv-act in${mode === 'in' ? ' on' : ''}`} onClick={() => pick('in')}>TOP UP</button>
          <button className={`hqv-act out${out ? ' on' : ''}`} onClick={() => pick('out')}>WITHDRAW</button>
        </div>

        {mode && (
          <div className="hqv-form">
            <label className="hqv-amt">
              <input inputMode="decimal" placeholder="0" value={amount} autoFocus
                onChange={e => setAmount(e.target.value.replace(/[^\d.,]/g, ''))} aria-label="Amount, GRAM" />
              <em>GRAM</em>
            </label>
            <div className="hqv-quick">
              {(out ? [] : QUICK).map(q => (
                <button key={q} onClick={() => setAmount(String(q))}>{q}</button>
              ))}
              {out && <button onClick={() => setAmount(String(Math.max(0, (v.balance - v.fee) / NANO).toFixed(2)))}>MAX</button>}
            </div>
            {out && (
              <p className="hqv-line"><span>Network fee</span><span>{gram(v.fee)}</span></p>
            )}
            {out && nano > 0 && (
              <p className="hqv-line strong"><span>Arrives to {short(address)}</span><span>{gram(nano)} GRAM</span></p>
            )}
            <button className={`hqv-go ${out ? 'out' : 'in'}`} disabled={busy || nano <= 0} onClick={out ? withdraw : topUp}>
              {busy ? '…' : out ? 'WITHDRAW' : 'CONFIRM IN WALLET'}
            </button>
          </div>
        )}

        {msg && <p className={`hqv-msg${msg.ok ? ' ok' : ''}`}>{msg.text}</p>}

        {v.history?.length > 0 && (
          <div className="hqv-hist">
            <small>HISTORY</small>
            {v.history.map(h => (
              <div key={h.id} className="hqv-row">
                <b>{LABEL[h.kind] || h.kind}</b>
                <span className={h.status === 'failed' ? 'fail' : h.amount > 0 ? 'plus' : ''}>
                  {h.status === 'failed' ? 'returned' : `${h.amount > 0 ? '+' : '−'}${gram(Math.abs(h.amount))}`}
                </span>
                {h.kind === 'withdraw' && h.status !== 'done' && h.status !== 'failed' && <em>SENDING…</em>}
              </div>
            ))}
          </div>
        )}

        <button className="hqv-off" onClick={() => { disconnectWallet(); onClose() }}>DISCONNECT WALLET</button>
      </div>
    </div>,
    document.body,
  )
}
