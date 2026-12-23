import { useEffect, useState } from 'react'
import { liveArt } from '../../../api/numberSniper'
import ComboLock from './ComboLock'
import { GiftImg, Practice } from './parts'

// Итог. Попали — на кейсе набирается номер, защёлка съезжает и крышка открывается: внутри подарок.
// Промах — кейс остаётся закрытым, показываем, какие номера достались бы.
const TEXT = {
  hit: ['Cracked!', 'In a real hunt this number would be yours.'],
  miss: ['So close', 'Someone was faster this time.'],
  passed: ['It went by', 'The number was gone before we could shoot.'],
  failed: ['Something broke', 'The hunt stopped on our side. Please start it again.'],
}

export default function Result({ hunt, onDone }) {
  const hit = hunt.status === 'hit'
  const [step, setStep] = useState(() => (window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 2 : 0))
  useEffect(() => {
    if (!hit) return
    const t = [setTimeout(() => { setStep(s => Math.max(s, 1)); window.Telegram?.WebApp?.HapticFeedback?.notificationOccurred?.('success') }, 1100),
      setTimeout(() => setStep(2), 1500)]
    return () => t.forEach(clearTimeout)
  }, [hit])
  const [title, text] = TEXT[hunt.status] || TEXT.failed
  return (
    <>
      <h1 className="ns-big">{title}</h1>
      <div className={`ns-box${hit && step === 2 ? ' open' : ''}`}>
        {hit && (
          <div className="ns-inside">
            <GiftImg src={liveArt(hunt.slug, hunt.start)} width="150" height="150" />
            <b>{hunt.title} #{hunt.number}</b>
          </div>
        )}
        <div className="ns-case ns-lid"><ComboLock text={String(hunt.number)} open={hit && step > 0} /></div>
      </div>
      <p className="ns-sub ns-mid">{text}</p>
      <Practice />
      {hunt.numbers.length > 0 && (
        <div className="ns-got"><small>Your gifts would get</small>
          <div>{hunt.numbers.map(n => <b key={n} className={n === hunt.number ? 'on' : ''}>{n}</b>)}</div>
        </div>
      )}
      <button className="ns-cta" onClick={onDone}>Hunt another number</button>
    </>
  )
}
