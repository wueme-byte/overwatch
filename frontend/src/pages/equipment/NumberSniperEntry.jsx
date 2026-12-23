import { useEffect, useRef, useState } from 'react'
import ComboLock from './ComboLock'

// Плашка NUMBER SNIPER на экране Equipment (23.12.2026), под AUTOBUY: ребристый кейс с кодовым замком.
// Нажали — замок набирает 777, защёлка съезжает, открывается экран. Стили — в equipment.css (.eq-ns):
// numberSniper.css приходит только вместе с самим экраном.
const DIAL_MS = 950, OPEN_MS = 1200

export default function NumberSniperEntry({ data, onOpen }) {
  const [step, setStep] = useState(0)             // 0 — закрыт, 1 — набирается, 2 — открыт
  const timers = useRef([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  const ready = data.gifts.filter(g => g.ready).reduce((n, g) => n + g.count, 0)
  const enter = () => {
    if (step) return
    import('./NumberSniperScreen')                // файл экрана — пока крутятся колёсики
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return onOpen()
    const haptic = window.Telegram?.WebApp?.HapticFeedback
    setStep(1)
    haptic?.selectionChanged?.()
    timers.current = [
      setTimeout(() => { setStep(2); haptic?.impactOccurred?.('rigid') }, DIAL_MS),
      setTimeout(() => { onOpen(); setStep(0) }, OPEN_MS),
    ]
  }
  return (
    <button className="eq-ns" onClick={enter}>
      <span className="eq-ns-lock"><ComboLock text={step ? '777' : '420'} open={step === 2} /></span>
      <span className={`eq-ns-st${ready ? ' on' : ''}`}>
        {!data.can_view ? 'NEW' : ready ? `${ready} READY` : 'WAITING FOR TELEGRAM'}
      </span>
      <b>NUMBER<br />SNIPER</b>
      <span className="eq-ns-sub">Crack the number<br />you want with<br />your own gifts.</span>
      <span className="eq-ns-go">{data.can_view ? 'Your gifts' : 'Set up'} ›</span>
    </button>
  )
}
