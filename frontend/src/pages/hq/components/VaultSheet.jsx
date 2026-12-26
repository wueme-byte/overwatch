import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import useSheetDrag from '../../../hooks/useSheetDrag'
import { sendToTreasury, disconnectWallet, walletBalance } from '../../../lib/ton'
import { vaultMe, vaultWithdraw, NANO } from '../../../api/vault'
import { requestId } from '../../../lib/requestId'
import VaultAmount from './VaultAmount'
import VaultBalance from './VaultBalance'
import VaultReceipts from './VaultReceipts'
import { short } from './vaultText'
import { isAppActive } from '../../../lib/appActive'
import './wallet.css'

/* Vault — кошелёк Overwatch (20.12.2026). 21.12: концепт «B · Терминал» (выбор владельца,
   холст кошелька): янтарный экран USER://VAULT (21.12, владелец: просто USER), мигающий курсор, история — бумажные чеки,
   свой цифровой набор вместо клавиатуры телефона (на маленьком экране она закрывала шторку).
   «+» на плашке в Portfolio открывает сразу пополнение (startMode='in').
   Bot Buy открывает её с нужной суммой (startAmount) и ждёт деньги (onBalance).
   Пока шторка открыта — баланс обновляется раз в 5 с: пополнение видно, как только сеть подтвердит. */
const GAS = NANO / 20            // 0.05 GRAM оставляем в кошельке на комиссию перевода

const ERRORS = {
  not_enough: 'not enough on balance',
  amount: 'amount out of range',
  paused: 'withdrawals paused for a moment',
  no_wallet: 'reconnect your wallet to confirm it',
  hold: 'new wallet — withdrawals not open yet',
  'Vault is offline': 'vault is offline — try again in a minute',
  wallet_changed: 'wallet changed — reopen vault',
  expired: 'close Overwatch and open it again',
  day_limit: 'daily limit reached — try tomorrow',
  slow_down: 'too many tries — wait a minute',
  no_chat: 'open the bot chat, press Start, try again',
  treasury_changed: 'top up is off for now — nothing was sent',
}

export default function VaultSheet({ address, initial, startMode = null, startAmount = '', onBalance, onClose }) {
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)
  const [v, setV] = useState(initial)
  const [mode, setMode] = useState(startMode)     // 'in' | 'out' | null
  const [amount, setAmount] = useState(startAmount)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)            // { ok, text }
  const rid = useRef(null)                        // номер текущего запроса на вывод
  const [wal, setWal] = useState(null)            // баланс подключённого кошелька (нано) — для MAX

  // баланс кошелька — когда открыли пополнение (для MAX)
  useEffect(() => {
    if (mode !== 'in') return
    let alive = true
    walletBalance(address).then(b => alive && setWal(b))
    return () => { alive = false }
  }, [mode, address])

  const told = useRef(onBalance)
  useEffect(() => { told.current = onBalance })
  useEffect(() => {
    let alive = true
    const fresh = x => { if (alive) { setV(x); told.current?.(x.balance) } }
    const tick = () => { if (isAppActive()) vaultMe().then(fresh).catch(() => {}) }
    const id = setInterval(tick, 5000)
    return () => { alive = false; clearInterval(id) }
  }, [])

  const nano = Math.round((parseFloat(amount) || 0) * NANO)
  const out = mode === 'out'
  const go = m => { rid.current = null; setMode(m); setAmount(''); setMsg(null) }
  const maxIn = wal == null ? null : Math.max(0, Math.floor((wal - GAS) / NANO * 100) / 100)
  const target = v.wallet || address              // куда уйдёт вывод: подтверждённый кошелёк

  const topUp = async () => {
    if (nano <= 0 || busy) return
    setBusy(true); setMsg(null)
    try {
      await sendToTreasury(v.treasury, nano, v.payload)
      go(null)
      setMsg({ ok: true, text: 'signed — lands on balance in a few seconds' })
    } catch (e) {
      setMsg({ ok: false, text: ERRORS[e?.code] || 'cancelled in wallet' })
    } finally { setBusy(false) }
  }

  const withdraw = async () => {
    if (nano <= 0 || busy) return
    setBusy(true); setMsg(null)
    try {
      // тот же номер, пока та же сумма: нажал ещё раз после обрыва связи — второго вывода не будет
      const next = await vaultWithdraw(nano, target, requestId(rid, nano))
      setV(next)
      go(null)
      const ask = next.history?.some(h => h.kind === 'withdraw' && h.status === 'confirm')
      setMsg({ ok: true, text: ask ? 'one more tap — press Yes in the bot chat' : 'withdrawal queued — on its way to your wallet' })
    } catch (e) {
      setMsg({ ok: false, text: ERRORS[e.code] || 'error — try again' })
    } finally { setBusy(false) }
  }

  const hist = v.history || []

  return createPortal(
    <div className="hqk">
      <button ref={backdropRef} className="hqk-bd" aria-label="Close" onClick={onClose} />
      <div ref={sheetRef} className="hqv" role="dialog" aria-label="Vault">
        <i className="hqv-grip" aria-hidden="true" />
        <div className="hqv-head">
          <span className="hqv-who">USER://VAULT</span>
          {/* 21.12 (владелец): адрес кошелька — здесь, как было («больше инфы») */}
          <span>NODE <b className={v.paused ? 'off' : ''}>{v.paused ? 'PAUSED' : 'ONLINE'}</b> · {short(address)}</span>
        </div>

        {mode
          ? <VaultAmount v={v} out={out} target={target} maxIn={maxIn} busy={busy} amount={amount} setAmount={setAmount}
              nano={nano} onConfirm={out ? withdraw : topUp} onBack={() => go(null)} />
          : <VaultBalance v={v} onOpen={go} />}

        {msg && <p className={`hqv-msg${msg.ok ? ' ok' : ''}`}>&gt; {msg.text}</p>}

        {!mode && hist.length > 0 && <VaultReceipts items={hist} />}

        {!mode && <button className="hqv-link off" onClick={() => { disconnectWallet(); onClose() }}>disconnect wallet</button>}
      </div>
    </div>,
    document.body,
  )
}
