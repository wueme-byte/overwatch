import { useEffect, useState } from 'react'
import { giftArt, liveArt } from '../../../api/numberSniper'
import ComboLock from './ComboLock'
import { num } from './format'
import { GiftImg, Padlock } from './parts'
import useBackButton from '../../../hooks/useBackButton'
import { POPUP } from '../../../lib/backStack'
import { isAppActive } from '../../../lib/appActive'

// Неулучшенные подарки человека: готовые горят и ведут к выбору номера, на остальные — окошко.
// Ниже — репетиция на чужой открытой коллекции: счётчик живой, подарки не нужны.

// На замке над подарками по очереди набираются номера, за которыми охотятся
const FAMOUS = ['77777', '42069', '31337', '55555', '10000', '12345']
function Showcase() {
  const [i, setI] = useState(0)
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => { if (isAppActive()) setI(n => (n + 1) % FAMOUS.length) }, 3500)
    return () => clearInterval(t)
  }, [])
  return <div className="ns-case"><ComboLock text={FAMOUS[i]} /></div>
}

const PRACTICE_GIFTS = 8
const label = g => g.name || `${g.price} ⭐ gift`

function hintOf(any, ready) {
  if (!any) return 'No gifts that can be upgraded yet. Limited gifts will show up here.'
  return ready ? 'Tap a glowing gift to choose its number.' : 'None is ready yet. They light up when Telegram opens upgrades.'
}

export default function Gifts({ data, onPick, onRules }) {
  const { gifts, practice } = data
  const [locked, setLocked] = useState(null)
  const anyReady = gifts.some(g => g.ready)
  return (
    <>
      <Showcase />
      <div className="ns-row"><h1>Your gifts</h1><button className="ns-link" onClick={onRules}>How it works</button></div>
      <p className="ns-sub">
        {hintOf(gifts.length > 0, anyReady)}
      </p>
      <div className="ns-grid">
        {gifts.map(g => (
          <button key={g.id} className={`ns-gift${g.ready ? ' ready' : ''}`}
            onClick={() => (g.ready ? onPick({ id: g.id, name: label(g), count: g.count, img: [giftArt(g.id)] }) : setLocked(g))}>
            <span className="ns-img"><img src={giftArt(g.id)} alt="" decoding="async" />{!g.ready && <Padlock />}</span>
            <b>{label(g)}</b><small>{g.count}</small>
          </button>
        ))}
      </div>
      {practice.length > 0 && (
        <section className="ns-try">
          <h2>Try it now</h2>
          <p className="ns-sub">Real counters, pretend gifts. Nothing is spent.</p>
          <div className="ns-strip">
            {practice.map(c => (
              <button key={c.id} onClick={() => onPick({ id: c.id, name: c.title, count: PRACTICE_GIFTS, img: liveArt(c.slug, c.now) })}>
                <GiftImg src={liveArt(c.slug, c.now)} width="104" height="104" loading="lazy" />
                <b>{c.title}</b><small>#{num(c.now)}</small>
              </button>
            ))}
          </div>
        </section>
      )}
      {locked && <NotReady gift={locked} onClose={() => setLocked(null)} />}
    </>
  )
}

function NotReady({ gift, onClose }) {
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  useBackButton(onClose, POPUP)
  return (
    <div className="ns-shade" onClick={onClose}>
      <div className="ns-pop" role="alertdialog" aria-label="Not ready yet" onClick={e => e.stopPropagation()}>
        <img src={giftArt(gift.id)} alt="" width="84" height="84" />
        <b>{gift.name || 'This gift'} is not ready yet</b>
        <span>Telegram has not opened upgrades for this gift. We will message you when it does.</span>
        <button className="ns-cta" onClick={onClose} autoFocus>OK</button>
      </div>
    </div>
  )
}
