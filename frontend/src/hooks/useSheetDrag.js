import { useEffect, useRef } from 'react'
import useBackButton from './useBackButton'
import { SHEET } from '../lib/backStack'

// Шторку снизу можно смахнуть пальцем вниз — за любое место, не только за полоску сверху
// (11.12.2026, просьба по шторке «Следить»).
//   * Тянем, только когда содержимое шторки прокручено до верха: иначе палец просто
//     прокручивает его, как обычно.
//   * Короткое касание (меньше START px) — обычный тап: кнопки и поле ввода работают.
//   * Отпустили ниже CLOSE px или смахнули быстро — шторка уезжает и закрывается,
//     иначе возвращается на место.
// sheetRef — сама шторка (она же прокручивается), backdropRef — затемнение под ней (по желанию).

const START = 8          // px: дальше этого — уже не тап, а перетаскивание
const CLOSE = 110        // px: отпустили ниже — закрываем
const FLICK = 0.6        // px/мс: такой быстрый взмах вниз закрывает и с меньшего расстояния
const OUT_MS = 220

export default function useSheetDrag(sheetRef, onClose, backdropRef) {
  const close = useRef(onClose)
  useEffect(() => { close.current = onClose })
  useBackButton(onClose, SHEET)

  useEffect(() => {
    const el = sheetRef.current
    if (!el) return
    let y0 = 0, dy = 0, dragging = false, armed = false
    let trail = []        // [время, y] за последние ~100 мс — скорость в момент отпускания

    const paint = (y, animate) => {
      el.style.transition = animate ? `transform ${OUT_MS}ms cubic-bezier(.2,.8,.2,1)` : 'none'
      el.style.transform = y ? `translateY(${y}px)` : ''
      const bd = backdropRef?.current
      if (bd) {
        bd.style.transition = animate ? `opacity ${OUT_MS}ms` : 'none'
        bd.style.opacity = String(Math.max(0, 1 - y / (el.offsetHeight || 1)))
      }
    }

    const onStart = e => {
      if (e.touches.length !== 1) return
      y0 = e.touches[0].clientY
      trail = [[performance.now(), y0]]
      dy = 0
      dragging = false
      armed = el.scrollTop <= 0          // содержимое у верха — можно тянуть шторку
    }

    const onMove = e => {
      if (!armed) return
      const y = e.touches[0].clientY, now = performance.now()
      dy = y - y0
      trail.push([now, y])
      while (trail.length > 2 && now - trail[0][0] > 100) trail.shift()
      if (!dragging) {
        if (dy < -START) { armed = false; return }     // палец вверх — это прокрутка
        if (dy < START) return
        dragging = true
      }
      e.preventDefault()                                // шторку тянем мы, а не прокрутка
      paint(Math.max(0, dy - START), false)
    }

    const onEnd = () => {
      if (!dragging) return
      dragging = false
      const [ta, ya] = trail[0], [tb, yb] = trail[trail.length - 1]
      const speed = (yb - ya) / Math.max(1, tb - ta)     // px/мс вниз у самого отпускания
      if (dy > CLOSE || (speed > FLICK && dy > 40)) {
        paint(el.offsetHeight, true)
        setTimeout(() => close.current?.(), OUT_MS)
      } else {
        paint(0, true)
      }
    }

    el.addEventListener('touchstart', onStart, { passive: true })
    el.addEventListener('touchmove', onMove, { passive: false })   // нужен preventDefault
    el.addEventListener('touchend', onEnd)
    el.addEventListener('touchcancel', onEnd)
    return () => {
      el.removeEventListener('touchstart', onStart)
      el.removeEventListener('touchmove', onMove)
      el.removeEventListener('touchend', onEnd)
      el.removeEventListener('touchcancel', onEnd)
    }
  }, [sheetRef, backdropRef])
}
