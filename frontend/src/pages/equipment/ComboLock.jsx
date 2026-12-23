import { useEffect, useState } from 'react'
import './comboLock.css'

/* Кодовый замок с чемодана (23.12.2026, идея владельца) — знак Number Sniper: стальная накладка с винтами,
   чёрные колёсики с насечкой, риска напротив цифр и защёлка. Поменялся text — колёсики докручиваются
   одно за другим; open — защёлка съезжает и загорается огонёк.
   Размер — переменной --cl (высота колёсика). bare — одни колёсики, без накладки. */
const DIGITS = Array.from({ length: 30 }, (_, i) => i % 10)      // три оборота: крутить есть куда

function Wheel({ digit, i }) {
  // первый кадр — сдвинуто на несколько цифр, дальше докручивается: замок «набирается» при появлении
  const [at, setAt] = useState(10 + ((digit + 4 + i) % 10))
  useEffect(() => {
    const id = requestAnimationFrame(() => setAt(10 + digit))
    return () => cancelAnimationFrame(id)
  }, [digit])
  return (
    <span className="cl-wheel">
      <span className="cl-strip" style={{ '--at': at, transitionDelay: `${i * 90}ms` }}>
        {DIGITS.map((d, k) => <i key={k}>{d}</i>)}
      </span>
    </span>
  )
}

export default function ComboLock({ text, open = false, bare = false }) {
  const wheels = <span className="cl-wheels">{[...text].map((d, i) => <Wheel key={i} digit={+d} i={i} />)}</span>
  if (bare) return <span className="cl-bare" aria-hidden="true">{wheels}</span>
  return (
    <span className={`cl${open ? ' open' : ''}`} aria-hidden="true">
      <span className="cl-screws"><i /><i /><i /><i /></span>
      <span className="cl-slot">{wheels}<span className="cl-mark" /></span>
      <span className="cl-latch"><i /></span>
    </span>
  )
}
