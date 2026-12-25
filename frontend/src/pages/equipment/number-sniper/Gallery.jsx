import { liveArt } from '../../../api/numberSniper'
import { luckOf } from '../../../lib/luckyNumber'
import { GiftImg } from './parts'

// Галерея пойманного (25.12.2026): только настоящие выстрелы, тренировка сюда не попадает
const day = s => new Date(s * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

export function CatchCard({ item }) {
  const luck = luckOf(item.number)
  return (
    <div className={`ns-catch${luck ? ' lucky' : ''}`}>
      <GiftImg src={liveArt(item.slug, item.number)} width="150" height="150" loading="lazy" />
      <strong>#{item.number}</strong><b>{item.title}</b><small>{luck || day(item.ended)}</small>
    </div>
  )
}

export default function Gallery({ items }) {
  return (
    <>
      <h1>Your catches</h1>
      <p className="ns-sub">{items.length} caught.</p>
      <div className="ns-catches">{items.map(x => <CatchCard key={x.id} item={x} />)}</div>
    </>
  )
}
