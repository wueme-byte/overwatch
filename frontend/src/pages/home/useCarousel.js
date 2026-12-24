import { useEffect, useRef, useState } from 'react'

/* Карусель карточек главной: какая в центре (active) и жест пальцем вбок.
   count — сколько карточек; dragOffset — на сколько px сдвинули пальцем прямо сейчас. */
export default function useCarousel(count) {
  const [active, setActive] = useState(0)
  const [dragOffset, setDragOffset] = useState(0)
  const [isTouching, setIsTouching] = useState(false)
  const touchStartX = useRef(null)
  const touchStartY = useRef(null)
  const isDragging = useRef(false)
  const gesture = useRef(null)      // направление жеста, решается один раз: 'x' — карусель, 'y' — страница
  const boxRef = useRef(null)

  // Палец по карточке вверх-вниз листает страницу (на маленьких экранах она не влезает),
  // вбок — переключает карточки. Раньше карусель гасила любое движение, и страницу
  // можно было листать только мимо карточек (07.12.2026, iPhone 7).
  // Отменяем прокрутку, только когда жест уже признан горизонтальным.
  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const handler = e => {
      if (gesture.current === 'x') e.preventDefault()
    }
    el.addEventListener('touchmove', handler, { passive: false })
    return () => el.removeEventListener('touchmove', handler)
  }, [])

  const next = () => setActive(i => (i + 1) % count)
  const prev = () => setActive(i => (i - 1 + count) % count)

  const onTouchStart = e => {
    touchStartX.current = e.touches[0].clientX
    touchStartY.current = e.touches[0].clientY
    isDragging.current = false
    gesture.current = null
    setIsTouching(true)
  }
  const onTouchMove = e => {
    if (touchStartX.current === null) return
    const dx = e.touches[0].clientX - touchStartX.current
    const dy = e.touches[0].clientY - touchStartY.current
    if (!gesture.current && Math.hypot(dx, dy) > 8) gesture.current = Math.abs(dx) > Math.abs(dy) ? 'x' : 'y'
    if (gesture.current === 'x') {
      isDragging.current = true
      setDragOffset(dx)
    }
  }
  const onTouchEnd = e => {
    setIsTouching(false)
    setDragOffset(0)
    if (!isDragging.current) return
    const diff = touchStartX.current - e.changedTouches[0].clientX
    if (diff > 40) next()
    else if (diff < -40) prev()
    touchStartX.current = null
    isDragging.current = false
    gesture.current = null
  }

  // касание прервал сам браузер (например, забрал жест под прокрутку) — просто всё сбросить
  const onTouchCancel = () => {
    setIsTouching(false)
    setDragOffset(0)
    touchStartX.current = null
    isDragging.current = false
    gesture.current = null
  }

  return { active, setActive, dragOffset, isTouching, boxRef, touch: { onTouchStart, onTouchMove, onTouchEnd, onTouchCancel } }
}
