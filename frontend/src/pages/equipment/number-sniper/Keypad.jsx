import { useEffect, useState } from 'react'
import { dropDigit, typeNumber } from '../../../lib/typeNumber'

/* Клавиатура банкомата (25.12.2026, фото владельца): серебристые цифры, справа красная — стереть всё, жёлтая —
   одну цифру, зелёная — вперёд. Набранный номер — на зелёном экранчике над клавишами:
   он всегда на виду, даже когда терминал не влез на маленький экран.
   round — номер захода: после выстрела первая цифра начинает новый номер, а не дописывает старый. */
const ROWS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 'tg', 0, '000']                // tg — знак Telegram на месте «00», не нажимается
const PLANE = 'M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z'

export default function Keypad({ value, max, round = 0, locked, go, ready, onChange, onGo }) {
  const [typing, setTyping] = useState(null)             // заход, в котором уже набирают
  const set = v => { setTyping(round); onChange(v) }
  const press = k => {
    if (locked) return
    window.Telegram?.WebApp?.HapticFeedback?.impactOccurred?.('light')
    set(typeNumber(value, k, max, typing !== round))
  }
  const erase = () => { if (!locked) set(dropDigit(value)) }
  useEffect(() => {                                      // с компьютера — обычными клавишами
    const onKey = e => {
      if (/^\d$/.test(e.key)) press(+e.key)
      else if (e.key === 'Backspace') erase()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  return (
    <div className="ns-pad" role="group" aria-label="Number">
      <p className="ns-typed" role="status">hunt <b>#{value || ''}</b><i /></p>
      {ROWS.map(k => k === 'tg'
        ? <span key={k} className={`ns-key digit tg${locked ? ' off' : ''}`} aria-hidden="true"><svg viewBox="0 0 24 24"><path d={PLANE} /></svg></span>
        : <button key={k} className="ns-key digit" disabled={locked} onClick={() => press(k)}>{k}</button>)}
      <button className="ns-key stop" disabled={locked || !value} onClick={() => set(0)}>Clear</button>
      <button className="ns-key other" disabled={locked || !value} onClick={erase}>Delete</button>
      <button className="ns-key go" disabled={locked || !ready} onClick={onGo}>{go}</button>
    </div>
  )
}
