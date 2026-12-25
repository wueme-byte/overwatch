import { useRef, useState } from 'react'
import useSheetDrag from '../../../../hooks/useSheetDrag'
import { MarketBadge } from '../CardDecor'
import { backdropCss } from '../../../../lib/backdropColors'
import Flags from '../../../equipment/Flags'
import { cfgLangOf } from '../../../equipment/cfgText'
import { searchText } from '../../../equipment/searchText'
import { initialLang, saveLang } from '../../../equipment/toolInfo'

// Шторка TARGET (14.12.2026): что ловить у одного подарка. Красная — цвет инструмента.
// Решения владельца 14.12: цель — одна из 5 слежек; о продаже пишем и ждём дальше;
// о подорожании тоже пишем («видно настроение владельца»).

const EVENTS = ['drop', 'rise', 'move', 'gone', 'back']     // надписи — searchText.js (EN/RU/UK, 21.12)

const fmt = v => Number(v).toFixed(2)
const giftImage = name => `https://nft.fragment.com/gift/${name.replace(/[^A-Za-z0-9#]/g, '').replace('#', '-').toLowerCase()}.medium.jpg`

export default function TargetSheet({ item, count = 0, max = 5, onClose, onLock }) {
  const [on, setOn] = useState(() => new Set(EVENTS))
  const [under, setUnder] = useState('')
  const [busy, setBusy] = useState(false)
  const [lang, setLangState] = useState(() => cfgLangOf(initialLang()))
  const setLang = id => { setLangState(id); saveLang(id) }
  const tx = searchText(lang).target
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
      <div ref={sheetRef} className="tg-sheet" style={{ '--c': '#ff4d5e' }}>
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
          <span className="tg-flags"><Flags short lang={lang} onPick={setLang} /></span>
        </div>
        <div className="tg-now">
          <span className="tg-now-l">{tx.now}</span>
          <b>{fmt(item.price_ton)}</b><span className="tg-cur">GRAM</span>
          <span style={{ marginLeft: 'auto' }}><MarketBadge name={item.marketplace} /></span>
        </div>

        <b className="tg-label">{tx.when}</b>
        <div className="tg-opts">
          {EVENTS.map(ev => (
            <div key={ev} className={`tg-opt${on.has(ev) ? ' on' : ''}`}>
              <button onClick={() => toggle(ev)} aria-pressed={on.has(ev)}>
                <i className="tg-box">{on.has(ev) ? '✓' : ''}</i>
                <span><b>{tx[ev][0]}</b><small>{tx[ev][1]}</small></span>
              </button>
              {ev === 'drop' && on.has('drop') && (
                <label className="tg-under">
                  <span>{tx.under}</span>
                  <input value={under} onChange={e => setUnder(e.target.value)} inputMode="decimal" placeholder={fmt(item.price_ton)} aria-label={`${tx.under}, GRAM`} />
                  <span>GRAM</span>
                </label>
              )}
            </div>
          ))}
        </div>

        <button className="tg-go" onClick={lock} disabled={!ready}>{busy ? tx.locking : tx.lock}</button>
        <span className="tg-foot">{tx.foot(count, max)}</span>
      </div>
    </div>
  )
}

