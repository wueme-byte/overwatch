import { useEffect, useRef, useState } from 'react'

/* Карточка главной «запускается» перед тем, как открыть экран (26.12.2026, Equipment): пока идёт короткая анимация,
   догружаются данные. Ждём не дольше MAX_MS — дальше экран догрузит сам. */
const MIN_MS = 810, MAX_MS = 1800          // 810 — три мигания курсора (EquipmentVisual.css, .term-cur)
const wait = ms => new Promise(done => setTimeout(done, ms))

export default function useOpening(active, go) {
  const [opening, setOpening] = useState(null)          // id карточки, которая запускается
  const run = useRef(0)
  useEffect(() => () => { run.current++ }, [active])    // ушли с карточки или с главной — не открываем
  const open = async card => {
    if (opening) return
    if (!card.prepare) return go(card.path)
    const mine = ++run.current, still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    window.Telegram?.WebApp?.HapticFeedback?.impactOccurred?.('light')
    setOpening(card.id)
    await Promise.all([wait(still ? 0 : MIN_MS), Promise.race([Promise.resolve(card.prepare()).catch(() => {}), wait(MAX_MS)])])
    if (mine === run.current) go(card.path)
    else setOpening(null)
  }
  return { opening, open }
}
