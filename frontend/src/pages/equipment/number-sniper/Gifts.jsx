import { useEffect, useState } from 'react'
import WatchEye from './WatchEye'
import { giftArt, liveArt } from '../../../api/numberSniper'
import { num } from './format'
import { CatchCard } from './Gallery'
import { GiftImg, Padlock } from './parts'
import useBackButton from '../../../hooks/useBackButton'
import { POPUP } from '../../../lib/backStack'

// Неулучшенные подарки человека: готовые горят и ведут к выбору номера, на остальные — окошко.
// Пристрелка (Range) открыта всегда. Ниже — пойманное и репетиция на чужой открытой коллекции: счётчик живой, подарки не нужны.

const PRACTICE_GIFTS = 8
const label = g => g.name || `${g.price} ⭐ gift`

function hintOf(any, ready) {
  if (!any) return 'No gifts that can be upgraded yet. Limited gifts will show up here.'
  return ready ? 'Tap a glowing gift to choose its number.' : 'None is ready yet. They light up when Telegram opens upgrades.'
}

const SHOWN = 8                        // последних поимок на этом экране, остальные — в галерее

export default function Gifts({ data, catches, onPick, onRules, onRange, onGallery }) {
  const { gifts, practice } = data
  const [locked, setLocked] = useState(null)
  const anyReady = gifts.some(g => g.ready)
  return (
    <>
      <button className="ns-hero" onClick={onRange} aria-label="Open the practice range">
        <WatchEye size="hero" now={76} target={77} arc={70} />
        <span><b>Practice range</b><small>Watch the numbers, pick one, take the shot. Nothing is spent.</small><em>Take aim</em></span>
      </button>
      <div className="ns-row"><h1 className="ns-h2">Your gifts</h1><button className="ns-link" onClick={onRules}>How it works</button></div>
      <p className="ns-sub">
        {hintOf(gifts.length > 0, anyReady)}
      </p>
      <div className="ns-grid">
        {gifts.length === 0 && [0, 1, 2].map(i => <span key={i} className="ns-empty" />)}
        {gifts.map(g => (
          <button key={g.id} className={`ns-gift${g.ready ? ' ready' : ''}`}
            onClick={() => (g.ready ? onPick({ id: g.id, name: label(g), count: g.count, img: [giftArt(g.id)] }) : setLocked(g))}>
            <span className="ns-img"><img src={giftArt(g.id)} alt="" decoding="async" />{!g.ready && <Padlock />}</span>
            <b>{label(g)}</b><small>{g.ready ? 'Ready' : 'Waiting'}</small><em>{g.count}</em>
          </button>
        ))}
      </div>
      <div className="ns-row"><h2>Your catches</h2>{catches.length > 0 && <button className="ns-link" onClick={onGallery}>See all {catches.length}</button>}</div>
      {catches.length > 0
        ? <div className="ns-strip">{catches.slice(0, SHOWN).map(x => <CatchCard key={x.key} item={x} />)}</div>
        : <p className="ns-sub">Land a number and it stays here.</p>}
      {practice.length > 0 && (
        <section className="ns-try">
          <h2>Live counters</h2>
          <p className="ns-sub">Real collections, pretend gifts. Nothing is spent.</p>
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
      {locked && <NotReady gift={locked} onClose={() => setLocked(null)} onRange={onRange} />}
    </>
  )
}

function NotReady({ gift, onClose, onRange }) {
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
        <span>Telegram has not opened upgrades for this gift. It lights up here as soon as that happens.</span>
        <button className="ns-cta" onClick={onRange} autoFocus>Practice now</button>
        <button className="ns-link" onClick={onClose}>Close</button>
      </div>
    </div>
  )
}
