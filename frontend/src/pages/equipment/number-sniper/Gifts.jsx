import { useRef, useState } from 'react'
import WatchEye from './WatchEye'
import { giftArt } from '../../../api/numberSniper'
import { CatchCard } from './Gallery'
import { Padlock, Pop } from './parts'

// Неулучшенные подарки человека: готовые горят и ведут к выбору номера, на остальные — окошко.
// Сверху две двери: Practice (Range) открыта всегда, Real hunt — когда хотя бы один подарок можно улучшить. Ниже — пойманное.

const label = g => g.name || `${g.price} ⭐ gift`

function hintOf(any, ready) {
  if (!any) return 'No gifts that can be upgraded yet. Limited gifts will show up here.'
  return ready ? 'Tap a glowing gift to choose its number.' : 'None is ready yet. They light up when Telegram opens upgrades.'
}

const SOON = { title: 'Real hunts open soon', text: 'We are testing them now. Practice works the same way and spends nothing.' }
const WAIT = { title: 'Waiting for your gift', text: 'When Telegram opens upgrades for one of your gifts, it lights up and this button turns green.' }
const notReady = g => ({
  img: giftArt(g.id), title: `${g.name || 'This gift'} is not ready yet`,
  text: 'Telegram has not opened upgrades for this gift. It lights up here as soon as that happens.',
})

const SHOWN = 8                        // последних поимок на этом экране, остальные — в галерее

export default function Gifts({ data, catches, onPick, onRules, onRange, onGallery }) {
  const { gifts } = data
  const [pop, setPop] = useState(null)
  const shelf = useRef(null)
  const ready = gifts.filter(g => g.ready), open = data.live && ready.length > 0
  const pick = g => onPick({ id: g.id, name: label(g), count: g.count, img: [giftArt(g.id)] })
  const real = () => {
    if (!open) return setPop(data.live ? WAIT : SOON)
    if (ready.length === 1) return pick(ready[0])
    shelf.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })      // подарков несколько — пусть выберет
  }
  return (
    <>
      <div className="ns-hero">
        <WatchEye size="hero" now={76} target={77} arc={70} />
        <span><b>Catch your number</b><small>We upgrade your gift right when the number comes up.</small></span>
        <div className="ns-doors">
          <button className="ns-cta plain" onClick={onRange}>Practice<small>Free, just try</small></button>
          <button className={`ns-cta${open ? '' : ' locked'}`} onClick={real}><span>{!open && <Padlock size={17} />}Real hunt</span><small>{!data.live ? 'Soon' : open ? 'Your gift is ready' : 'Waits for your gift'}</small></button>
        </div>
      </div>
      <div className="ns-row"><h1 className="ns-h2">Your gifts</h1><button className="ns-link" onClick={onRules}>How it works</button></div>
      <p className="ns-sub">
        {hintOf(gifts.length > 0, ready.length > 0)}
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
        : <p className="ns-sub">Numbers from your real hunts stay here.</p>}
      {pop && <Pop {...pop} action="Practice now" onAction={onRange} onClose={() => setPop(null)} />}
    </>
  )
}
