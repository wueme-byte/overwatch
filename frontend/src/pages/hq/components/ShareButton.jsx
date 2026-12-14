import { useState } from 'react'
import { prepareShare } from '../../../api/hq'
import { notify, FAILED } from '../../../lib/notify'

/* «Поделиться портфелем» — чёрный кружок с зелёной обводкой и стандартным значком в правом нижнем углу кольца (14.12.2026): сервер рисует карточку круга
   (sharecard.py), Telegram открывает окно «выбери чат» (WebApp.shareMessage, Bot API 8.0+). */
export default function ShareButton() {
  const [busy, setBusy] = useState(false)
  const wa = window.Telegram?.WebApp
  const can = !!wa?.shareMessage && wa.isVersionAtLeast?.('8.0')

  const share = async () => {
    if (busy) return
    if (!can) { notify('Update Telegram to share your portfolio'); return }
    setBusy(true)
    try { wa.HapticFeedback?.impactOccurred('light') } catch { /* без вибро */ }
    try {
      const id = await prepareShare()
      wa.shareMessage(id)
    } catch (e) {
      notify(e.status === 429 ? 'One moment — try again in a few seconds' : FAILED)
    } finally {
      setBusy(false)
    }
  }

  return (
    <button className={`hq-share${busy ? ' busy' : ''}`} onClick={share} aria-label="Share portfolio">
      {/* стандартный значок «поделиться» (как на iPhone): квадрат и стрелка вверх */}
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 3v12M7.5 7.5L12 3l4.5 4.5" /><path d="M8 11H6a2 2 0 00-2 2v6a2 2 0 002 2h12a2 2 0 002-2v-6a2 2 0 00-2-2h-2" />
      </svg>
    </button>
  )
}
