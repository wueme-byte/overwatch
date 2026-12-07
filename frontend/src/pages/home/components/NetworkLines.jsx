// Линии «сети» на фоне главной: расходятся от радара (~50%, 17%) за края экрана.
// Неподвижные линии — один SVG, он рисуется один раз. Всё, что движется
// (бегущие штрихи и пульсирующие узлы), — отдельные слои HTML, их двигает
// видеокарта через transform/opacity. (07.12.2026: раньше штрихи бежали через
// stroke-dashoffset, а узлы росли через r — весь экранный SVG перерисовывался
// 60 раз в секунду, и телефон грелся на главной.)
import { useLayoutEffect, useRef, useState } from 'react'

const FROM = [50, 17]   // точка, откуда идут линии (в % экрана)

// неподвижные линии: [x1, y1, x2, y2] в %, цвет, толщина
const STATIC = [
  [50, 17, -5, -2, 'rgba(139,92,246,0.18)', 0.7],
  [20, 8, -8, 18, 'rgba(139,92,246,0.1)', 0.5],
  [50, 17, -5, 30, 'rgba(139,92,246,0.12)', 0.6],
  [14, 26, -6, 42, 'rgba(139,92,246,0.08)', 0.5],
  [50, 17, 108, 28, 'rgba(139,92,246,0.12)', 0.6],
  [50, 17, -5, 75, 'rgba(139,92,246,0.1)', 0.6],
  [22, 52, -6, 60, 'rgba(139,92,246,0.07)', 0.4],
  [50, 17, 108, 72, 'rgba(139,92,246,0.1)', 0.6],
  [50, 17, 50, 105, 'rgba(139,92,246,0.1)', 0.6],
]

// бегущие штрихи поверх трёх линий: конец линии в %, цвет, толщина,
// штрих и шаг узора (как было в stroke-dasharray), скорость px/с, сдвиг фазы
const FLOWS = [
  { to: [-5, -2], color: 'rgba(167,139,250,0.4)', width: 0.7, dash: 4, step: 22, speed: 45, phase: 0 },
  { to: [-5, 30], color: 'rgba(167,139,250,0.3)', width: 0.6, dash: 3, step: 31, speed: 48, phase: 0.3 },
  { to: [50, 105], color: 'rgba(167,139,250,0.2)', width: 0.6, dash: 3, step: 31, speed: 48, phase: 1.8 },
]

// узлы: центр в %, цвет, задержка пульса. Все одного размера и пульсируют
// радиусом 2 → 3 px (так было и раньше: анимация перебивала заданные радиусы)
const NODE_R = 2
const NODES = [
  [20, 8, '#7c3aed', 0],
  [14, 26, '#7c3aed', 0.5],
  [87, 25, '#a78bfa', 0.8],
  [22, 52, '#7c3aed', 1.5],
  [78, 50, '#a78bfa', 2],
  [50, 60, '#7c3aed', 1.1],
]

const CSS = `
@keyframes ow-flow { from { transform: translateX(calc(-1 * var(--step))); } to { transform: translateX(0); } }
@keyframes ow-node { 0%, 100% { opacity: 0.6; transform: scale(1); } 50% { opacity: 1; transform: scale(1.5); } }
@media (prefers-reduced-motion: reduce) { .ow-net-move { animation: none !important; } }
`

// Штрихи вдоль линии: узкая полоска, повёрнутая по линии; внутри неё лента
// с узором едет на один шаг и начинает заново — шов не виден
function Flow({ box, to, color, width, dash, step, speed, phase }) {
  const x1 = FROM[0] / 100 * box.w, y1 = FROM[1] / 100 * box.h
  const x2 = to[0] / 100 * box.w, y2 = to[1] / 100 * box.h
  const len = Math.hypot(x2 - x1, y2 - y1)
  const dur = step / speed
  return (
    <div style={{
      position: 'absolute', left: x1, top: y1 - width / 2, width: len, height: width,
      transformOrigin: '0 50%', transform: `rotate(${Math.atan2(y2 - y1, x2 - x1)}rad)`, overflow: 'hidden',
    }}>
      <div className="ow-net-move" style={{
        position: 'absolute', top: 0, bottom: 0, left: 0, width: len + step, '--step': `${step}px`,
        background: `repeating-linear-gradient(90deg, ${color} 0 ${dash}px, transparent ${dash}px ${step}px)`,
        animation: `ow-flow ${dur}s linear ${-(phase % dur)}s infinite`,
      }}/>
    </div>
  )
}

export default function NetworkLines() {
  const ref = useRef(null)
  const [box, setBox] = useState(null)
  useLayoutEffect(() => {
    const el = ref.current
    const ro = new ResizeObserver(() => setBox({ w: el.clientWidth, h: el.clientHeight }))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  return (
    <div ref={ref} style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 0 }}>
      <style>{CSS}</style>
      <svg style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', overflow: 'visible' }}>
        {STATIC.map(([x1, y1, x2, y2, stroke, w], i) => (
          <line key={i} x1={`${x1}%`} y1={`${y1}%`} x2={`${x2}%`} y2={`${y2}%`} stroke={stroke} strokeWidth={w}/>
        ))}
      </svg>
      {box && FLOWS.map((f, i) => <Flow key={i} box={box} {...f}/>)}
      {NODES.map(([x, y, color, delay], i) => (
        <div key={i} className="ow-net-move" style={{
          position: 'absolute', left: `calc(${x}% - ${NODE_R}px)`, top: `calc(${y}% - ${NODE_R}px)`,
          width: NODE_R * 2, height: NODE_R * 2, borderRadius: '50%', background: color,
          animation: `ow-node 3s ease-in-out ${delay}s infinite`,
        }}/>
      ))}
    </div>
  )
}
