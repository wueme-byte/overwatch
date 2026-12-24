import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { strikeList } from '../../api/strike'
import { gram } from '../../api/vault'
import Bolt from './strike/Bolt'
import StrikeList from './strike/StrikeList'
import StrikeNew from './strike/StrikeNew'
import './strike.css'
import useBackButton from '../../hooks/useBackButton'
import { INNER } from '../../lib/backStack'

/* Strike (для людей — AUTOBUY, 23.12) — автовыкуп (21.12.2026, макет «Strike v2» на холсте кошелька). Фиолетовый с молнией:
   единственный инструмент, который тратит деньги, — и это видно.
   Два вида: список Strike человека (ARMED / PAUSED, куплено x/y, последние выстрелы HIT/MISS)
   и настройка: подарок, модели, фоны, где покупать (All markets), правило цены (не дороже X
   или на N% ниже флора), сколько штук, срок работы, итог «заплатишь не больше» и хватает ли Vault.
   Покупает кассир (vault/cashier.py + strike/engine.py); здесь — только заявки. */

function subtitle(view, data) {
  if (view === 'new') return 'Buys new listings the second they appear'
  if (!data) return 'Loading…'
  return `${data.strikes.filter(s => s.active && s.bought < s.qty).length} armed · Vault ${gram(data.balance)}`
}

export default function StrikeScreen({ onClose }) {
  const [data, setData] = useState(null)       // ответ кассира
  const [view, setView] = useState('list')     // 'list' | 'new'
  const [error, setError] = useState('')

  const load = () => strikeList().then(d => { setData(d); setError('') }).catch(e => setError(e.status === 403 ? 'closed' : 'offline'))
  useEffect(() => { load() }, [])

  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const back = view === 'new' ? () => setView('list') : onClose
  useBackButton(back, INNER)

  return createPortal(
    <div className="stk" role="dialog" aria-label="Autobuy">
      <div className="stk-in">
        <div className="stk-head">
          <button className="stk-back" aria-label="Back" onClick={back}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><polyline points="15 18 9 12 15 6" /></svg>
          </button>
          <span className="stk-badge"><Bolt size={20} color="#a78bfa" /></span>
          <span style={{ flex: 1, minWidth: 0 }}>
            <b className="stk-title">AUTOBUY</b>
            <span className="stk-sub">
              {subtitle(view, data)}
            </span>
          </span>
          {view === 'list' && data && <button className="stk-new" onClick={() => setView('new')}>+ NEW</button>}
        </div>

        {error && <p className="stk-note">{error === 'closed' ? 'Autobuy is not open for you yet.' : 'Autobuy is offline — try again in a minute.'}</p>}
        {data?.paused && <p className="stk-note warn">Paused for a moment — nothing is being bought.</p>}

        {data && view === 'list' && <StrikeList data={data} reload={load} onNew={() => setView('new')} />}
        {data && view === 'new' && <StrikeNew data={data} onDone={() => { load(); setView('list') }} />}
      </div>
    </div>,
    document.body,
  )
}
