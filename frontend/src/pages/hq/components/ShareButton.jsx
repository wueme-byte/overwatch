import { useState } from 'react'
import { prepareShare } from '../../../api/hq'
import { notify, FAILED } from '../../../lib/notify'

/* «Поделиться портфелем» — круглая зелёная кнопка в правом нижнем углу кольца Portfolio (14.12.2026): сервер рисует карточку круга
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
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z" /></svg>
      <b>SHARE</b>
    </button>
  )
}
