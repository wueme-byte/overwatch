import { useState } from 'react'
import { BOX, nearestPoint } from '../../../../../lib/radarLayout'

// Палец на радаре: какая маска под ним (hover), какая нажата (pressed — увеличена) и какой сектор
// подсвечен (focus). Отпустил — onPick(имя), если модель есть в продаже.
export function useRadarPress(L, available, onPick) {
  const [focus, setFocus] = useState(null)       // сектор, подсвеченный подписью снизу
  const [hover, setHover] = useState(null)       // модель под пальцем
  const [pressed, setPressed] = useState(null)   // маска под нажатым пальцем — она увеличена

  const toLocal = e => {
    const r = e.currentTarget.getBoundingClientRect()
    return { x: (e.clientX - r.left) * BOX / r.width, y: (e.clientY - r.top) * BOX / r.height }
  }
  // маски выбираются в любом секторе, даже если подсвечен другой: тогда подсветка
  // снимается совсем, а не переезжает в сектор под пальцем (07.12.2026, раньше переезжала)
  const pointAt = e => { const { x, y } = toLocal(e); return nearestPoint(L.points, x, y, L.size) }
  const onDown = e => {
    e.currentTarget.setPointerCapture?.(e.pointerId)
    const p = pointAt(e)
    if (p && focus !== null && p.g !== focus) setFocus(null)
    setPressed(p ? p.name : '')
    if (p) setHover(p.name)
  }
  const onMove = e => {
    if (pressed === null && e.pointerType !== 'mouse') return
    const p = pointAt(e)
    if (p && p.name !== hover) setHover(p.name)
    if (pressed !== null && (p ? p.name : '') !== pressed) setPressed(p ? p.name : '')
  }
  const onUp = e => {
    const p = pointAt(e)
    if (p && focus !== null && p.g !== focus) setFocus(null)
    if (p && available(p.name)) {
      onPick(p.name)
      setHover(p.name)
    }
    setPressed(null)
  }

  return {
    focus, setFocus, hover, pressed,
    reset: () => { setFocus(null); setHover(null) },
    handlers: { onPointerDown: onDown, onPointerMove: onMove, onPointerUp: onUp, onPointerCancel: () => setPressed(null) },
  }
}
