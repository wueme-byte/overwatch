import { useState } from 'react'
import { gram, NANO } from '../../../api/vault'
import { Down, Plus } from './VaultIcons'
import { short, when } from './vaultText'

/* Vault, ввод суммы: пополнение (out: false) или вывод (out: true), свой цифровой набор.
   21.12 (владелец): 10/50/250 ПРИБАВЛЯЮТ к сумме (250 + 250 = 500, + 10 = 260) — вспыхнули и погасли;
   MAX — всё, что есть в кошельке, минус запас на комиссию сети (maxIn). */
const QUICK_IN = [10, 50, 250]
const QUICK_OUT = [['25%', 0.25], ['50%', 0.5], ['MAX', 1]]
const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '.', '0', '⌫']
const MAX_LEN = 10

const fmt = n => (Number.isInteger(n) ? String(n) : n.toFixed(2))

// ввод с цифрового набора: не больше 2 знаков после точки, без ведущих нулей
function press(value, key) {
  if (key === '⌫') return value.slice(0, -1)
  if (value.length >= MAX_LEN) return value
  if (key === '.') return value.includes('.') ? value : (value || '0') + '.'
  if (value.includes('.') && value.split('.')[1].length >= 2) return value
  if (value === '0') return key
  return value + key
}

function ConfirmText({ busy, out }) {
  if (busy) return '[ … ]'
  return out ? <>[ <Down /> WITHDRAW ]</> : <>[ <Plus /> CONFIRM IN WALLET ]</>
}

function QuickIn({ maxIn, setAmount }) {
  const [flash, setFlash] = useState(null)        // какая кнопка сейчас вспыхнула
  const add = q => {
    setAmount(a => fmt(Math.round(((parseFloat(a) || 0) + q) * 100) / 100))
    setFlash(q)
    setTimeout(() => setFlash(f => (f === q ? null : f)), 380)
  }
  return (
    <>
      {QUICK_IN.map(q => (
        <button key={q} className={flash === q ? 'flash' : ''} onClick={() => add(q)}>{q}</button>
      ))}
      <button disabled={!maxIn} onClick={() => maxIn && setAmount(fmt(maxIn))}>MAX</button>
    </>
  )
}

export default function VaultAmount({ v, out, target, maxIn, busy, amount, setAmount, nano, onConfirm, onBack }) {
  const maxOut = Math.max(0, v.balance - v.fee)
  return (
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
          ? QUICK_OUT.map(([t, k]) => (
            <button key={t} onClick={() => setAmount((Math.floor(maxOut * k / NANO * 100) / 100).toFixed(2))}>{t}</button>
          ))
          : <QuickIn maxIn={maxIn} setAmount={setAmount} />}
      </div>
      <div className="hqv-pad">
        {KEYS.map(k => (
          <button key={k} aria-label={k === '⌫' ? 'Delete' : k} onClick={() => setAmount(a => press(a, k))}>{k}</button>
        ))}
      </div>
      <button className="hqv-btn solid big" disabled={busy || nano <= 0 || (out && !!v.hold_until)} onClick={onConfirm}>
        <ConfirmText busy={busy} out={out} />
      </button>
      <button className="hqv-link" onClick={onBack}>&lt; back</button>
    </>
  )
}
