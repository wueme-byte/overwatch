import { useEffect, useRef, useState } from 'react'
import './comboLock.css'

/* Кодовый замок с чемодана (23.12.2026, идея владельца) — знак Number Sniper: стальная накладка с винтами,
   чёрные колёсики с насечкой, риска напротив цифр и защёлка. Поменялся text — колёсики докручиваются
   одно за другим; open — защёлка съезжает и загорается огонёк.
   onChange — замок рабочий: колёсики крутят пальцем (или стрелками), нули в начале приглушены.
   Размер — переменной --cl (высота колёсика). bare — одни колёсики, без накладки. */
const DIGITS = Array.from({ length: 30 }, (_, i) => i % 10)      // три оборота: крутить есть куда
const STEP = 0.72                                                // высота цифры в долях --cl, как в css

function Wheel({ digit, i, dim, onTurn }) {
  // первый кадр — сдвинуто на несколько цифр, дальше докручивается: замок «набирается» при появлении
  const [at, setAt] = useState(10 + ((digit + 4 + i) % 10))
  const [drag, setDrag] = useState(null)                         // на сколько цифр утянули пальцем
  const grab = useRef(null)
  useEffect(() => {
    const id = requestAnimationFrame(() => setAt(10 + digit))
    return () => cancelAnimationFrame(id)
  }, [digit])

  const turn = by => { onTurn(((digit + by) % 10 + 10) % 10); window.Telegram?.WebApp?.HapticFeedback?.selectionChanged?.() }
  const pulled = y => Math.max(-9, Math.min(9, (grab.current.y - y) / grab.current.step))
  const hands = onTurn && {
    role: 'spinbutton', tabIndex: 0, 'aria-label': `Digit ${i + 1}`, 'aria-valuenow': digit, 'aria-valuemin': 0, 'aria-valuemax': 9,
    onKeyDown: e => { const by = { ArrowUp: 1, ArrowDown: -1 }[e.key]; if (by) { e.preventDefault(); turn(by) } },
    onPointerDown: e => {
      e.currentTarget.setPointerCapture(e.pointerId)
      grab.current = { y: e.clientY, step: e.currentTarget.offsetHeight * STEP, box: e.currentTarget.getBoundingClientRect() }
    },
    onPointerMove: e => { if (grab.current) setDrag(pulled(e.clientY)) },
    onPointerUp: e => {
      const g = grab.current
      if (!g) return
      // по месту, где отпустили, а не по drag: последний pointermove браузер иногда угадывает с перелётом
      const by = Math.round(pulled(e.clientY))
      grab.current = null
      setDrag(null)
      if (by) turn(by)
      // просто нажали: верх колёсика — цифра назад, низ — вперёд (туда же, куда видна соседняя)
      else if (Math.abs(g.y - e.clientY) < 5) turn(e.clientY < g.box.top + g.box.height / 2 ? -1 : 1)
    },
    onPointerCancel: () => { grab.current = null; setDrag(null) },
  }
  return (
    <span className={`cl-wheel${dim ? ' dim' : ''}${onTurn ? ' hand' : ''}`} {...hands}>
      <span className={`cl-strip${drag !== null ? ' held' : ''}`} style={{ '--at': at + (drag || 0), transitionDelay: onTurn ? undefined : `${i * 90}ms` }}>
        {DIGITS.map((d, k) => <i key={k}>{d}</i>)}
      </span>
    </span>
  )
}

export default function ComboLock({ text, open = false, bare = false, onChange }) {
  const lead = onChange ? text.length - String(+text).length : 0
  const wheels = (
    <span className="cl-wheels">
      {[...text].map((d, i) => (
        <Wheel key={i} digit={+d} i={i} dim={i < lead} onTurn={onChange && (v => onChange(text.slice(0, i) + v + text.slice(i + 1)))} />
      ))}
    </span>
  )
  const hidden = onChange ? undefined : true
  if (bare) return <span className="cl-bare" aria-hidden={hidden}>{wheels}</span>
  return (
    <span className={`cl${open ? ' open' : ''}`} aria-hidden={hidden}>
      <span className="cl-screws"><i /><i /><i /><i /></span>
      <span className="cl-slot">{wheels}<span className="cl-mark" /></span>
      <span className="cl-latch"><i /></span>
    </span>
  )
}
