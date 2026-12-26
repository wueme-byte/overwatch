import '@fontsource/saira-stencil-one/latin-400.css'
import { useEffect, useRef, useState } from 'react'
import { isAppActive } from '../../../lib/appActive'

/* Кнопка NUMBER SNIPER на экране Equipment (25.12.2026, выбор владельца) — кусочек нашего банкомата (Keypad.jsx):
   экранчик, две цифры и зелёная клавиша-стрелка. Идёт охота — на экранчике её номер, иначе по кругу SHOW
   (номера и смайлики);
   на 67 цифры качаются по очереди (мем six seven). Имя набито краской, как на заводе.
   Нажали — стрелка продавилась, на экранчике 777, открывается экран. Стили — в equipment.css (.eq-ns):
   screen.css приходит только вместе с самим экраном. */
const OPEN_MS = 340
const SHOW = [555, '( ^.^ )', 777, 420, 67, '(:'], NEXT_MS = 2600
const ARROW = 'M5 1H28Q31 1 33 3L41 13Q43 15 41 17L33 27Q31 29 28 29H5Q1 29 1 25V5Q1 1 5 1Z'

export default function NumberSniperEntry({ data, onOpen }) {
  const [pressed, setPressed] = useState(false)
  const [turn, setTurn] = useState(0)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])
  const hunting = data.hunt?.status === 'active' ? data.hunt.number : null
  useEffect(() => {
    if (hunting) return
    const t = setInterval(() => { if (isAppActive()) setTurn(x => (x + 1) % SHOW.length) }, NEXT_MS)
    return () => clearInterval(t)
  }, [hunting])
  const shown = pressed ? 777 : hunting || SHOW[turn]
  const enter = () => {
    if (pressed) return
    import('./index')                // файл экрана — пока клавиша продавлена
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return onOpen()
    window.Telegram?.WebApp?.HapticFeedback?.impactOccurred?.('rigid')
    setPressed(true)
    timer.current = setTimeout(() => { onOpen(); setPressed(false) }, OPEN_MS)
  }
  return (
    <button className={`eq-q eq-ns${pressed ? ' down' : ''}`} onClick={enter} aria-label={hunting ? `Number Sniper, hunting #${hunting}` : 'Number Sniper'}>
      <span className={`eq-ns-lcd${String(shown).length > 4 ? ' long' : ''}`}>{typeof shown === 'number' && '#'}{shown === 67 ? <span className="eq-ns-67"><b>6</b><b>7</b></span> : shown}<i /></span>
      <span className="eq-ns-keys" aria-hidden="true">
        <i>0</i><i>1</i>
        <svg viewBox="-1 -1 45 36">
          <path className="edge" d={ARROW} transform="translate(0 4)" />
          <g><path className="face" d={ARROW} /><path className="lit" d="M5 2.4H28Q30.5 2.4 32 4" /><path className="arrow" d="M9 15h19m-7-7l7 7-7 7" /></g>
        </svg>
      </span>
      <b className="eq-ns-name">Number Sniper</b>
    </button>
  )
}
