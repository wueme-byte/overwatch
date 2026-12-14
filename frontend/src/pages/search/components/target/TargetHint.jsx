import { useState } from 'react'
import { loadPref, savePref } from '../../../../lib/cloudPrefs'

// Подсказка один раз: «зажми лот, чтобы взять в цель» (14.12.2026). Тап — закрыть навсегда.
const KEY = 'ow:hint:target'

export default function TargetHint() {
  const [show, setShow] = useState(() => !loadPref(KEY, false))
  if (!show) return null
  const close = () => { savePref(KEY, true); setShow(false) }
  return (
    <button className="tg-hint" onClick={close}>
      <span className="tg-hint-finger" aria-hidden="true">
        <i /><svg viewBox="0 0 24 24"><path d="M9 11V5.5a1.5 1.5 0 013 0V11m0-1.5a1.5 1.5 0 013 0V11m0-.5a1.5 1.5 0 013 0V15a6 6 0 01-6 6h-1a6 6 0 01-5-2.7L3.5 15a1.5 1.5 0 012.4-1.8L9 16V11" /></svg>
      </span>
      <span className="tg-hint-txt"><b>Hold a lot to <em>TARGET</em> it</b><small>Get pinged on every move of that one gift</small></span>
      <span className="tg-hint-x" aria-hidden="true">✕</span>
    </button>
  )
}
