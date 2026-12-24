import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import useSheetDrag from '../../../hooks/useSheetDrag'
import { sendToTreasury, disconnectWallet, walletBalance } from '../../../lib/ton'
import { vaultMe, vaultWithdraw, gram, NANO } from '../../../api/vault'
import { requestId } from '../../../lib/requestId'
import gramLogo from '../../../assets/markets/gram.png'

/* Vault — кошелёк Overwatch (20.12.2026). 21.12: концепт «B · Терминал» (выбор владельца,
   холст кошелька): янтарный экран USER://VAULT (21.12, владелец: просто USER), мигающий курсор, история — бумажные чеки,
   свой цифровой набор вместо клавиатуры телефона (на маленьком экране она закрывала шторку).
   «+» на плашке в Portfolio открывает сразу пополнение (startMode='in').
   Пока шторка открыта — баланс обновляется раз в 5 с: пополнение видно, как только сеть подтвердит. */
// 21.12 (владелец): 10/50/250 ПРИБАВЛЯЮТ к сумме (250 + 250 = 500, + 10 = 260) — вспыхнули и погасли;
// MAX — всё, что есть в кошельке, минус запас на комиссию сети
const QUICK_IN = [10, 50, 250]
const GAS = NANO / 20            // 0.05 GRAM оставляем в кошельке на комиссию перевода
const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '.', '0', '⌫']
const MAX_LEN = 10

const ERRORS = {
  not_enough: 'not enough on balance',
  amount: 'amount out of range',
  paused: 'withdrawals paused for a moment',
  no_wallet: 'reconnect your wallet to confirm it',
  hold: 'new wallet — withdrawals not open yet',
  'Vault is offline': 'vault is offline — try again in a minute',
  wallet_changed: 'wallet changed — reopen vault',
}

// заголовок чека: пополнение, вывод, покупка Autobuy (ещё не куплено или не вышло — AUTOBUY)
const RECEIPT = { deposit: 'TOP UP', withdraw: 'WITHDRAW', buy: 'BOUGHT' }

function short(a) {
  return a && a.length > 10 ? `${a.slice(0, 4)}…${a.slice(-4)}` : a || ''
}

function when(ts) {
  const d = new Date(ts * 1000)
  const p = n => String(n).padStart(2, '0')
  return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`
}

// ввод с цифрового набора: не больше 2 знаков после точки, без ведущих нулей
function press(value, key) {
  if (key === '⌫') return value.slice(0, -1)
  if (value.length >= MAX_LEN) return value
  if (key === '.') return value.includes('.') ? value : (value || '0') + '.'
  if (value.includes('.') && value.split('.')[1].length >= 2) return value
  if (value === '0') return key
  return value + key
}

const Plus = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
)
// вывод — стрелка вниз (21.12, владелец): деньги «спускаются» из Vault к тебе в кошелёк
const Down = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 5v14M6 13l6 6 6-6" /></svg>
)

export default function VaultSheet({ address, initial, startMode = null, onClose }) {
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)
  const [v, setV] = useState(initial)
  const [mode, setMode] = useState(startMode)     // 'in' | 'out' | null
  const [amount, setAmount] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)            // { ok, text }
  const [flash, setFlash] = useState(null)        // какая быстрая кнопка сейчас вспыхнула
  const rid = useRef(null)                        // номер текущего запроса на вывод
  const [wal, setWal] = useState(null)            // баланс подключённого кошелька (нано) — для MAX

  // баланс кошелька — когда открыли пополнение (для MAX)
  useEffect(() => {
    if (mode !== 'in') return
    let alive = true
    walletBalance(address).then(b => alive && setWal(b))
    return () => { alive = false }
  }, [mode, address])

  useEffect(() => {
    let alive = true
    const tick = () => vaultMe().then(x => alive && setV(x)).catch(() => {})
    const id = setInterval(tick, 5000)
    return () => { alive = false; clearInterval(id) }
  }, [])

  const nano = Math.round((parseFloat(amount) || 0) * NANO)
  const out = mode === 'out'
  const go = m => { rid.current = null; setMode(m); setAmount(''); setMsg(null) }
  const fmt = n => (Number.isInteger(n) ? String(n) : n.toFixed(2))
  const add = q => {
    setAmount(a => fmt(Math.round(((parseFloat(a) || 0) + q) * 100) / 100))
    setFlash(q)
    setTimeout(() => setFlash(f => (f === q ? null : f)), 380)
  }
  const maxIn = wal == null ? null : Math.max(0, Math.floor((wal - GAS) / NANO * 100) / 100)
  const target = v.wallet || address              // куда уйдёт вывод: подтверждённый кошелёк
  const maxOut = Math.max(0, v.balance - v.fee)

  const topUp = async () => {
    if (nano <= 0 || busy) return
    setBusy(true); setMsg(null)
    try {
      await sendToTreasury(v.treasury, nano, v.payload)
      go(null)
      setMsg({ ok: true, text: 'signed — lands on balance in a few seconds' })
    } catch {
      setMsg({ ok: false, text: 'cancelled in wallet' })
    } finally { setBusy(false) }
  }

  const withdraw = async () => {
    if (nano <= 0 || busy) return
    setBusy(true); setMsg(null)
    try {
      // тот же номер, пока та же сумма: нажал ещё раз после обрыва связи — второго вывода не будет
      setV(await vaultWithdraw(nano, target, requestId(rid, nano)))
      go(null)
      setMsg({ ok: true, text: 'withdrawal queued — on its way to your wallet' })
    } catch (e) {
      setMsg({ ok: false, text: ERRORS[e.code] || 'error — try again' })
    } finally { setBusy(false) }
  }

  // сводка по истории: сколько пришло, ушло, комиссий (по последним записям, что отдаёт кассир)
  const hist = v.history || []
  const done = hist.filter(h => h.status !== 'failed')
  const totIn = done.filter(h => h.kind === 'deposit').reduce((a, h) => a + h.amount, 0)
  const totOut = done.filter(h => h.kind === 'withdraw').reduce((a, h) => a + (h.meta?.payout || 0), 0)
  const totFee = done.filter(h => h.kind === 'withdraw').reduce((a, h) => a + (h.meta?.fee || 0), 0)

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

        {!mode && (
          <>
            <div className="hqv-screen">
              <small>&gt; BALANCE</small>
              <div className="hqv-big">
                <span>{gram(v.balance)}</span>
                <img src={gramLogo} alt="GRAM" />
                <i className="hqv-cur" aria-hidden="true" />
              </div>
              <div className="hqv-stats">
                <span>IN <b className="in">+{gram(totIn)}</b></span>
                <span>OUT <b>−{gram(totOut)}</b></span>
                <span>FEES <b>{gram(totFee)}</b></span>
              </div>
            </div>
            <div className="hqv-acts">
              <button className="hqv-btn solid" onClick={() => go('in')}>[ <Plus /> TOP UP ]</button>
              <button className="hqv-btn" onClick={() => go('out')}>[ <Down /> WITHDRAW ]</button>
            </div>
          </>
        )}

        {mode && (
          <>
            <div className="hqv-screen">
              <small>&gt; {out ? 'WITHDRAW' : 'DEPOSIT'} --amount</small>
              <div className="hqv-big">
                <span className={amount ? '' : 'dim'}>{amount || '0'}</span>
                <i className="hqv-cur" aria-hidden="true" />
                <em>GRAM</em>
              </div>
              <div className="hqv-sub">
                {out
                  ? <>&gt; to {short(target)} · fee {gram(v.fee)} · {v.hold_until ? `new wallet, opens ${when(v.hold_until)}` : `max ${gram(maxOut)}`}</>
                  : <>&gt; balance after: <b>{gram(v.balance + nano)}</b> · code {v.code}</>}
              </div>
            </div>
            <div className="hqv-quick">
              {out
                ? [['25%', 0.25], ['50%', 0.5], ['MAX', 1]].map(([t, k]) => (
                  <button key={t} onClick={() => setAmount((Math.floor(maxOut * k / NANO * 100) / 100).toFixed(2))}>{t}</button>
                ))
                : <>
                  {QUICK_IN.map(q => (
                    <button key={q} className={flash === q ? 'flash' : ''} onClick={() => add(q)}>{q}</button>
                  ))}
                  <button disabled={!maxIn} onClick={() => maxIn && setAmount(fmt(maxIn))}>MAX</button>
                </>}
            </div>
            <div className="hqv-pad">
              {KEYS.map(k => (
                <button key={k} aria-label={k === '⌫' ? 'Delete' : k} onClick={() => setAmount(a => press(a, k))}>{k}</button>
              ))}
            </div>
            <button className="hqv-btn solid big" disabled={busy || nano <= 0 || (out && !!v.hold_until)} onClick={out ? withdraw : topUp}>
              {busy ? '[ … ]' : out ? <>[ <Down /> WITHDRAW ]</> : <>[ <Plus /> CONFIRM IN WALLET ]</>}
            </button>
            <button className="hqv-link" onClick={() => go(null)}>&lt; back</button>
          </>
        )}

        {msg && <p className={`hqv-msg${msg.ok ? ' ok' : ''}`}>&gt; {msg.text}</p>}

        {!mode && hist.length > 0 && (
          <div className="hqv-paper">
            <div className="hqv-paper-h"><span>RECEIPTS</span><span>{hist.length}</span></div>
            {hist.map(h => {
              const dep = h.kind === 'deposit'
              const buy = h.kind === 'buy'
              const failed = h.status === 'failed'
              const sending = !dep && !failed && h.status !== 'done'
              const tx = h.meta?.tx
              return (
                <div key={h.id} className="hqv-rec">
                  <span>
                    <b>{buy && h.status !== 'done' ? 'AUTOBUY' : RECEIPT[h.kind] || h.kind}</b>
                    <small>
                      #{h.id} · {when(h.created)}
                      {buy && h.meta?.gift && ` · ${h.meta.gift}`}
                      {!dep && ` · ${buy ? 'delivery' : 'fee'} ${gram(h.meta?.fee || 0)}`}
                      {tx && ` · tx ${tx.slice(0, 4)}…${tx.slice(-4)}`}
                      {sending && (buy ? ' · buying…' : ' · sending…')}
                      {failed && ' · returned'}
                    </small>
                  </span>
                  <b className={failed ? 'void' : dep ? 'plus' : ''}>{dep ? '+' : '−'}{gram(Math.abs(h.amount))}</b>
                </div>
              )
            })}
          </div>
        )}

        {!mode && <button className="hqv-link off" onClick={() => { disconnectWallet(); onClose() }}>disconnect wallet</button>}
      </div>
    </div>,
    document.body,
  )
}
