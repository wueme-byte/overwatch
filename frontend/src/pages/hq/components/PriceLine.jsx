/* Линия цены подарка в центре прицела: флор его КОЛЛЕКЦИИ за последние 7 дней (hq.py → series).
   История копится только по коллекциям (history.py), по фонам её пока нет — поэтому линия
   подписана «COLL. FLOOR». Переключатель 30D убран (09.12): данных за месяц ещё нет. */

const W = 120, H = 24, DAY = 86400, PERIOD = 7

// цвет — по итогу недели: рост зелёный, падение красное (не цвет подарка)
const UP = '#34e07a', DOWN = '#ff4d5e'

export default function PriceLine({ points }) {
  // период отсчитываем от последней точки: она — «сейчас» (снимок раз в час)
  const end = points?.length ? points[points.length - 1][0] : 0
  const pts = (points || []).filter(p => p[0] >= end - PERIOD * DAY)

  let body
  if (pts.length < 2) {
    body = <div className="hqp-none">NO PRICE HISTORY YET</div>
  } else {
    const t0 = pts[0][0], t1 = pts[pts.length - 1][0]
    const lo = Math.min(...pts.map(p => p[1])), hi = Math.max(...pts.map(p => p[1]))
    const x = t => ((t - t0) / (t1 - t0 || 1)) * W
    const y = v => H - 2 - ((v - lo) / (hi - lo || 1)) * (H - 4)
    const d = pts.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join('')
    const first = pts[0][1], last = pts[pts.length - 1][1]
    const pct = (last - first) / first * 100
    const color = pct >= 0 ? UP : DOWN
    body = (
      <>
        <svg className="hqp-svg" width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
          <path className="hqp-fill" d={`${d}L${W} ${H}L0 ${H}Z`} fill={color} fillOpacity=".12" />
          <path className="hqp-draw" pathLength="1" d={d} fill="none" stroke={color} strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
          <circle className="hqp-dot" cx={x(t1)} cy={y(last)} r="2.5" fill={color} />
        </svg>
        <div className="hqp-row">
          <span className={pct >= 0 ? 'up' : 'dn'}>{pct >= 0 ? '▲' : '▼'} {Math.abs(pct).toFixed(1)}%</span>
          <span className="hqp-days">COLL. FLOOR</span>
        </div>
      </>
    )
  }

  return (
    <div className="hqp">
      {body}
    </div>
  )
}
