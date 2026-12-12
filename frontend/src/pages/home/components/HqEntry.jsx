import { useRef, useState, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { tgAgent } from '../../../api/hq'
import './HqEntry.css'

/* Вход в штаб (в интерфейсе — «Portfolio», 09.12): плашка «Touch to unlock Portfolio»
   с сенсором отпечатка справа.
   Тап — луч проходит по отпечатку, линии загораются зелёным, «Identity confirmed»,
   и через ~0.8 с открывается /hq: штаб раскрывается кругом из точки отпечатка
   (координаты передаём в state перехода). Видна только тем, кому сервер открыл штаб. */

const SCAN_MS = 780

// линии отпечатка: 7 незамкнутых овалов, разрыв снизу
function fpPath(i) {
  const rx = 3 + i * 3.5, ry = 4 + i * 3.9, cx = 30, cy = 31
  const g = (22 + i * 3) * Math.PI / 180, a0 = Math.PI / 2 + g, a1 = Math.PI / 2 - g
  const P = a => `${(cx + rx * Math.cos(a)).toFixed(1)} ${(cy + ry * Math.sin(a)).toFixed(1)}`
  return `M${P(a0)} A${rx} ${ry} 0 1 1 ${P(a1)}`
}
const FP = Array.from({ length: 7 }, (_, i) => fpPath(i))

export const Fingerprint = ({ className }) => (
  <svg className={className} viewBox="0 0 60 60" aria-hidden="true">
    <g fill="none" strokeWidth="2" strokeLinecap="round">
      {FP.map((d, i) => <path key={i} pathLength="1" d={d} style={{ '--i': i }} />)}
    </g>
  </svg>
)

const haptic = (kind) => {
  try {
    const h = window.Telegram?.WebApp?.HapticFeedback
    if (kind === 'ok') h?.notificationOccurred('success')
    else h?.impactOccurred('medium')
  } catch { /* без вибро — не страшно */ }
}

export default function HqEntry({ light }) {
  const navigate = useNavigate()
  const padRef = useRef(null)
  const timers = useRef([])
  const [on, setOn] = useState(false)
  const { pathname } = useLocation()

  // вернулись из штаба — сенсор снова ждёт касания
  useEffect(() => {
    if (pathname !== '/hq') return
    return () => setOn(false)
  }, [pathname])
  const agent = tgAgent()

  useEffect(() => {
    import('../../hq')   // файл штаба — заранее, чтобы после скана он открылся сразу
    const t = timers.current
    return () => t.forEach(clearTimeout)
  }, [])

  const enter = () => {
    if (on) return
    setOn(true)
    haptic()
    const r = padRef.current.getBoundingClientRect()
    const origin = { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) }
    timers.current.push(setTimeout(() => haptic('ok'), SCAN_MS - 200))
    timers.current.push(setTimeout(() => navigate('/hq', { state: { origin } }), SCAN_MS))
  }

  return (
    <button className={`hqe${on ? ' on' : ''}${light?.live ? ' live' : ''}`} onClick={enter} aria-label="Touch to unlock Portfolio"
      style={light ? { '--lr': light.rgb[0], '--lg': light.rgb[1], '--lb': light.rgb[2], '--lit-a': light.a } : undefined}>
      <span className="hqe-light" aria-hidden="true" />
      <span className="hqe-pulse" />
      <span className="hqe-pad" ref={padRef}>
        <Fingerprint className="hqe-base" />
        <Fingerprint className="hqe-lit" />
        <i className="hqe-beam" />
      </span>
      <span className="hqe-t hqe-t1">
        <b>Touch to unlock Portfolio</b>
        <small>Gifts · Value · Equipment</small>
      </span>
      <span className="hqe-t hqe-t2">
        <b>Identity confirmed</b>
        <small>Welcome back{agent.letter ? `, agent ${agent.letter}` : ''}</small>
      </span>
    </button>
  )
}
