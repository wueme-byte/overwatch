import { useState } from 'react'
import { prepareShare } from '../../../api/hq'
import { notify, FAILED } from '../../../lib/notify'

/* «Поделиться портфелем» — прозрачный кружок с зелёной обводкой и значком «переслать» в правом нижнем углу кольца (14.12.2026): сервер рисует карточку круга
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
      {/* значок «переслать»: стрелка выходит снизу и уходит вправо */}
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M15 6l5 5-5 5" /><path d="M4 19v-2.5A5.5 5.5 0 019.5 11H20" />
      </svg>
    </button>
  )
}
