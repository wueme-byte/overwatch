import { useRef, useState } from 'react'
import WatchEye from './WatchEye'
import { giftArt } from '../../../api/numberSniper'
import { CatchCard } from './Gallery'
import { eta, num } from './format'
import { Padlock, Pop } from './parts'

// Неулучшенные подарки человека: готовые горят и ведут к выбору номера, на остальные — окошко.
// Сверху три двери: Alert (бот зовёт, улучшает человек) и Real hunt — когда хотя бы один подарок можно улучшить,
// Practice (Range) — всегда. Ниже — номера, которых человек ждёт, подарки и пойманное.

const label = g => g.name || `${g.price} ⭐ gift`

function hintOf(any, ready) {
  if (!any) return 'No gifts that can be upgraded yet. Limited gifts will show up here.'
  return ready ? 'Tap a glowing gift to choose its number.' : 'None is ready yet. They light up when Telegram opens upgrades.'
}

const SOON = { title: 'Real hunts open soon', text: 'Until then use Alert: the bot calls you, and you tap Upgrade yourself.' }
const WAIT = { title: 'Waiting for your gift', text: 'When Telegram opens upgrades for one of your gifts, it lights up and this button turns green.' }
const notReady = g => ({
  img: giftArt(g.id), title: `${g.name || 'This gift'} is not ready yet`,
  text: 'Telegram has not opened upgrades for this gift. It lights up here as soon as that happens.',
})

const alertLine = a => (a.status !== 'active' ? { hit: 'It is yours!', miss: `You got #${a.got}` }[a.status] || 'It went by'
  : a.left === 0 ? 'Tap now!' : `${num(a.left)} to go${a.rate > 0 ? ` · ${eta(a.left + 1, a.rate)}` : ''}`)

const SHOWN = 8                        // последних поимок на этом экране, остальные — в галерее

export default function Gifts({ data, catches, alerts, onAlert, onPick, onRules, onRange, onGallery }) {
  const { gifts } = data
  const [pop, setPop] = useState(null)
  const [calling, setCalling] = useState(false)       // нажали Alert, осталось выбрать подарок
  const shelf = useRef(null)
  const ready = gifts.filter(g => g.ready), open = data.live && ready.length > 0
  const pick = (g, call = calling) => onPick({ id: g.id, name: label(g), count: g.count, img: [giftArt(g.id)] }, call)
  const real = () => {
    if (!open) return setPop(data.live ? WAIT : SOON)
    choose(false)
  }
  const choose = call => {
    if (ready.length === 1) return pick(ready[0], call)
    setCalling(call)
    shelf.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })      // подарков несколько — пусть выберет
  }
  return (
    <>
      <div className="ns-hero">
        <WatchEye size="hero" now={76} target={77} arc={70} />
        <span><b>Catch your number</b><small>Put it on your own gift.</small></span>
        <div className="ns-doors">
          <button className={`ns-cta wide${ready.length ? '' : ' locked'}`} onClick={() => (ready.length ? choose(true) : setPop(WAIT))}><span>{!ready.length && <Padlock size={17} />}Alert</span><small>You tap, we time it</small></button>
          <button className="ns-cta plain" onClick={onRange}>Practice<small>Free, just try</small></button>
          <button className={`ns-cta${open ? '' : ' locked'}`} onClick={real}><span>{!open && <Padlock size={17} />}Real hunt</span><small>{!data.live ? 'Soon' : open ? 'Your gift is ready' : 'Waits for your gift'}</small></button>
        </div>
      </div>
      {alerts.length > 0 && <>
        <div className="ns-row"><h2>Your alerts</h2></div>
        {alerts.map(a => (
          <button key={a.id} className={`ns-alert ${a.status}${a.status === 'active' && a.left <= 2 ? ' near' : ''}`} onClick={() => onAlert(a.id)}>
            <img src={giftArt(a.gift_id)} alt="" width="44" height="44" decoding="async" /><span><b>#{a.number}</b><small>{a.title}</small></span><em>{alertLine(a)}</em>
          </button>
        ))}
      </>}
      <div className="ns-row"><h1 className="ns-h2">Your gifts</h1><button className="ns-link" onClick={onRules}>How it works</button></div>
      <p className="ns-sub">
        {calling ? 'Which gift will you upgrade? Tap it.' : hintOf(gifts.length > 0, ready.length > 0)}
      </p>
      <div className="ns-grid" ref={shelf}>
        {gifts.length === 0 && [0, 1, 2].map(i => <span key={i} className="ns-empty" />)}
        {gifts.map(g => (
          <button key={g.id} className={`ns-gift${g.ready ? ' ready' : ''}`}
            onClick={() => (g.ready ? pick(g) : setPop(notReady(g)))}>
            <span className="ns-img"><img src={giftArt(g.id)} alt="" decoding="async" />{!g.ready && <Padlock />}</span>
            <b>{label(g)}</b><small>{g.ready ? 'Ready' : 'Waiting'}</small><em>{g.count}</em>
          </button>
        ))}
      </div>
      <div className="ns-row"><h2>Your catches</h2>{catches.length > 0 && <button className="ns-link" onClick={onGallery}>See all {catches.length}</button>}</div>
      {catches.length > 0
        ? <div className="ns-strip">{catches.slice(0, SHOWN).map(x => <CatchCard key={x.id} item={x} />)}</div>
        : <p className="ns-sub">Numbers you really caught stay here.</p>}
      {pop && <Pop {...pop} action="Practice now" onAction={onRange} onClose={() => setPop(null)} />}
    </>
  )
}
