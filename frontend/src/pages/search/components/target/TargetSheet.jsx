import { useRef, useState } from 'react'
import useSheetDrag from '../../../../hooks/useSheetDrag'
import { MarketBadge } from '../CardDecor'
import { backdropCss } from '../../../../lib/backdropColors'

// Шторка TARGET (14.12.2026): что ловить у одного подарка. Красная — цвет инструмента.
// Решения владельца 14.12: цель — одна из 5 слежек; о продаже пишем и ждём дальше;
// о подорожании тоже пишем («видно настроение владельца»).
const MONO = "'JetBrains Mono', ui-monospace, monospace"

const EVENTS = [
  { key: 'drop', title: 'Price drops', sub: 'Any cut — or only under your price' },
  { key: 'rise', title: 'Price goes up', sub: 'See how the owner feels about it' },
  { key: 'move', title: 'Moves to another market', sub: 'Where it went and for how much' },
  { key: 'gone', title: 'Sold or taken off sale', sub: 'Who knows — we keep watching it' },
  { key: 'back', title: 'Back on sale', sub: 'The moment it’s listed again' },
]

const fmt = v => Number(v).toFixed(2)
const giftImage = name => `https://nft.fragment.com/gift/${name.replace(/[^A-Za-z0-9#]/g, '').replace('#', '-').toLowerCase()}.medium.jpg`

export default function TargetSheet({ item, count = 0, max = 5, onClose, onLock }) {
  const [on, setOn] = useState(() => new Set(EVENTS.map(e => e.key)))
  const [under, setUnder] = useState('')
  const [busy, setBusy] = useState(false)
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)

  const toggle = k => setOn(prev => { const n = new Set(prev); n.has(k) ? n.delete(k) : n.add(k); return n })
  const bd = item.attributes?.Backdrop
  const ready = on.size > 0 && !busy

  async function lock() {
    setBusy(true)
    try { await onLock({ events: [...on], under: Number(String(under).replace(',', '.')) || null }) } finally { setBusy(false) }
  }

  return (
    <div className="tg-sheet-wrap">
      <button ref={backdropRef} aria-label="Close" onClick={onClose} className="tg-veil" />
      <div ref={sheetRef} className="tg-sheet">
        <i className="tg-grab" aria-hidden="true" />
        <div className="tg-head">
          <span className="tg-pic" style={{ background: bd ? backdropCss(bd) : '#1b1622' }}>
            <img src={item.image_url || giftImage(item.name)} alt="" onError={e => { e.currentTarget.style.visibility = 'hidden' }} />
          </span>
          <span className="tg-head-t">
            <span className="tg-kicker">◎ TARGET</span>
            <b>{item.name}</b>
            <small>{[item.model, bd].filter(Boolean).join(' · ')}</small>
          </span>
        </div>
        <div className="tg-now">
          <span className="tg-now-l">NOW</span>
          <b>{fmt(item.price_ton)}</b><span className="tg-cur">TON</span>
          <span style={{ marginLeft: 'auto' }}><MarketBadge name={item.marketplace} /></span>
        </div>

        <span className="tg-label">PING ME WHEN</span>
        <div className="tg-opts">
          {EVENTS.map(ev => (
            <div key={ev.key} className={`tg-opt${on.has(ev.key) ? ' on' : ''}`}>
              <button onClick={() => toggle(ev.key)} aria-pressed={on.has(ev.key)}>
                <i className="tg-box">{on.has(ev.key) ? '✓' : ''}</i>
                <span><b>{ev.title}</b><small>{ev.sub}</small></span>
              </button>
              {ev.key === 'drop' && on.has('drop') && (
                <label className="tg-under">
                  <span>only under</span>
                  <input value={under} onChange={e => setUnder(e.target.value)} inputMode="decimal" placeholder={fmt(item.price_ton)} aria-label="Only under this price, TON" />
                  <span>TON</span>
                </label>
              )}
            </div>
          ))}
        </div>

        <button className="tg-go" onClick={lock} disabled={!ready}>{busy ? 'Locking…' : 'LOCK TARGET'}</button>
        <span className="tg-foot" style={{ fontFamily: MONO }}>1 of your {max} overwatches · checked every ~2 min · {count} / {max}</span>
      </div>
    </div>
  )
}

