import { useEffect } from 'react'

// Экран со своей прокруткой не пружинит у края на iPhone (26.12.2026, Number Sniper): за пружиной прыгала
// приклеенная снизу клавиатура — вниз дрожала, вверх уезжала вместе с терминалом.
// iOS 16+ хватает overscroll-behavior: none, iOS 15 его не знает — там гасим сам жест, пока он не начался.

const SLOP = 1            // px: прокрутка бывает дробной

/** Палец тянет экран за край: dx, dy — путь пальца от касания. */
export function pastEdge({ scrollTop, clientHeight, scrollHeight }, dx, dy) {
  if (Math.abs(dy) <= Math.abs(dx)) return false          // вбок: полоски с подарками, ползунки
  return dy > 0 ? scrollTop <= SLOP : scrollTop + clientHeight >= scrollHeight - SLOP
}

export default function useNoBounce(ref) {
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let x = 0, y = 0
    const start = e => { x = e.touches[0].clientX; y = e.touches[0].clientY }
    const move = e => {
      const t = e.touches[0]
      if (e.touches.length === 1 && e.cancelable && pastEdge(el, t.clientX - x, t.clientY - y)) e.preventDefault()
    }
    el.addEventListener('touchstart', start, { passive: true })
    el.addEventListener('touchmove', move, { passive: false })      // нужен preventDefault
    return () => {
      el.removeEventListener('touchstart', start)
      el.removeEventListener('touchmove', move)
    }
  }, [ref])
}
