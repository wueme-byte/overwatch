import { useId } from 'react'
import useNearScreen from '../../../hooks/useNearScreen'
import { trendPct, trendColor } from './trend'

/* Недельная линия флора под ценой карточки коллекции (страница Search).
   Изюминка — «след кометы»: начало недели почти прозрачное, к концу линия набирает цвет
   (рост — зелёный, падение — красный, почти без изменений — серый), на конце — светящаяся
   точка «где цена сейчас». Рисуется, только когда карточка подъехала к экрану, и один раз
   прорисовывается слева направо. Постоянных анимаций нет: 125 карточек не греют телефон. */

const W = 60, H = 14

export default function Trendline({ points }) {
  const [ref, near] = useNearScreen()
  const id = useId().replace(/:/g, '')
  const pct = trendPct(points)
  // блок с «датчиком видимости» есть всегда: линии приходят позже карточек, и датчик
  // должен уже стоять, когда они появятся
  if (pct == null) return <div ref={ref} className="tl" />
  const col = trendColor(pct)
  const lo = Math.min(...points), hi = Math.max(...points)
  const x = i => i / (points.length - 1) * W
  const y = v => H - 2 - (v - lo) / (hi - lo || 1) * (H - 4)
  const d = points.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join('')
  const endY = y(points[points.length - 1]) / H * 100

  return (
    <div ref={ref} className="tl" style={{ '--c': col }}>
      {near && (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true">
            <defs>
              <linearGradient id={`s${id}`} x1="0" x2="1" y1="0" y2="0">
                <stop offset="0" stopColor={col} stopOpacity=".12" />
                <stop offset=".7" stopColor={col} stopOpacity=".7" />
                <stop offset="1" stopColor={col} stopOpacity="1" />
              </linearGradient>
              <linearGradient id={`f${id}`} x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor={col} stopOpacity=".18" />
                <stop offset="1" stopColor={col} stopOpacity="0" />
              </linearGradient>
            </defs>
            <path className="tl-fill" d={`${d}L${W} ${H}L0 ${H}Z`} fill={`url(#f${id})`} />
            <path className="tl-line" pathLength="1" d={d} fill="none" stroke={`url(#s${id})`}
              strokeWidth="1.4" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
          </svg>
          {/* точка «сейчас» — HTML, чтобы осталась круглой при растянутой по ширине линии */}
          <i className="tl-dot" style={{ top: `${endY}%` }} />
        </>
      )}
    </div>
  )
}
