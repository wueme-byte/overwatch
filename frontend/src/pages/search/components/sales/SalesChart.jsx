import { money, priceRange } from './salesMath'

// Точка — продажа, линия — цена этого лота. Зелёные точки выше линии: столько уже платили, и это дороже лота.
// Продажа далеко за обычными ценами прижата к краю и нарисована кольцом.
const W = 340, H = 168, LEFT = 8, RIGHT = 46, TOP = 10, BOTTOM = 10

export default function SalesChart({ sales, price, from, now, picked, onPick }) {
  const [lo, hi] = priceRange(sales, price)
  const x = t => LEFT + (W - LEFT - RIGHT) * (t - from) / (now - from || 1)
  const y = p => TOP + (H - TOP - BOTTOM) * (hi - p) / (hi - lo)
  const lotY = y(price)
  const marks = [hi - (hi - lo) * 0.08, lo + (hi - lo) * 0.08].filter(p => Math.abs(y(p) - lotY) > 16)

  // палец по графику — ближайшая продажа
  const pick = e => {
    const box = e.currentTarget.getBoundingClientRect()
    const px = (e.clientX - box.left) * W / box.width, py = (e.clientY - box.top) * H / box.height
    const far = s => (x(s.t) - px) ** 2 + (y(Math.min(hi, Math.max(lo, s.p))) - py) ** 2
    onPick(sales.reduce((a, b) => (far(b) < far(a) ? b : a)))
  }

  return (
    <svg className="sh-chart" viewBox={`0 0 ${W} ${H}`} onPointerDown={pick} aria-hidden="true">
      {marks.map(p => <text key={p} x={W - 4} y={y(p) + 4} className="sh-axis">{money(Math.round(p))}</text>)}
      <line x1={LEFT} x2={W - RIGHT + 4} y1={lotY} y2={lotY} className="sh-lot" />
      <text x={W - 4} y={lotY + 4} className="sh-axis lot">{money(price)}</text>
      {sales.map(s => {
        const out = s.p < lo || s.p > hi, on = s === picked
        return (
          <circle key={`${s.n}-${s.t}`} cx={x(s.t)} cy={y(Math.min(hi, Math.max(lo, s.p)))} r={on ? 6.5 : 4}
            className={`sh-dot${s.p > price ? ' up' : ''}${out ? ' out' : ''}${on ? ' on' : ''}`} />
        )
      })}
    </svg>
  )
}
