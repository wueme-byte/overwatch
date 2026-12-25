import { fmtTon, thumb } from '../fmt'

/* Весь инвентарь (лист «List of all gifts»): строка — коллекция, как в легенде кольца:
   цвет куска, картинка, название и НОМЕРА подарков, справа доля в стоимости и по количеству.
   Тап по строке — закрыть лист и показать коллекцию на кольце. */

const MAX_NUMS = 4

function numbers(gifts) {
  const n = [...gifts].sort((a, b) => (b.floor_ton || 0) - (a.floor_ton || 0)).map(g => `#${g.number}`)
  if (gifts.length === 1) return `${n[0]}${gifts[0].backdrop ? ' · ' + gifts[0].backdrop : ''}`
  return n.slice(0, MAX_NUMS).join(' · ') + (n.length > MAX_NUMS ? ` +${n.length - MAX_NUMS}` : '')
}

export default function GiftList({ slices, gifts, colors, total, regular, selected, onSelect }) {
  if (!slices.length) return null
  const all = slices.reduce((a, s) => a + s.count, 0)
  const byKey = new Map(slices.map(s => [s.key, []]))
  for (const g of gifts) byKey.get(g.collection || g.title)?.push(g)
  return (
    <div className="hqg">
      <div className="hqg-head"><span /><span className="hq-lb">COLLECTION</span><span className="hq-lb">VALUE</span><span className="hq-lb">COUNT</span></div>
      {slices.map(s => (
        <button key={s.key} className={`hqg-row${selected === s.key ? ' on' : ''}`} onClick={() => onSelect(s.key)}>
          <i className="hqg-dot" style={{ background: colors.get(s.key) || '#59606b' }} />
          <span className="hqg-name">
            <span className="hqg-t">
              <img src={thumb(s.top.image)} alt="" loading="lazy" onError={e => { e.currentTarget.style.visibility = 'hidden' }} />
              <b>{s.name}</b>
            </span>
            <small>{numbers(byKey.get(s.key))}</small>
          </span>
          <span className="hqg-v"><b>{(s.value / total * 100).toFixed(1)}%</b><small>{fmtTon(s.value)} GRAM</small></span>
          <span className="hqg-v c"><b>{(s.count / all * 100).toFixed(1)}%</b><small>×{s.count}</small></span>
        </button>
      ))}
      {regular > 0 && (
        <div className="hqg-row hqg-reg">
          <i className="hqg-dot" style={{ background: 'rgba(255,255,255,.3)' }} />
          <span className="hqg-name"><span className="hqg-t"><b>Regular gifts</b></span><small>not upgraded · no market price</small></span>
          <span className="hqg-v"><b>—</b></span>
          <span className="hqg-v c"><b>×{regular}</b></span>
        </div>
      )}
    </div>
  )
}
