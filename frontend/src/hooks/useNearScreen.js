import { useState, useEffect, useRef } from 'react'

// Картинку коллекции грузим, только когда карточка подъехала к экрану на ~полэкрана.
// Встроенный loading="lazy" не подходит: Chrome/Android заранее тянет всё в пределах
// 1250–2500px, а весь грид ~3500px — выходило 125 картинок (~10 МБ) сразу.
// Наблюдаем внутри прокручиваемого грида (data-lazy-root в pages/search/index.jsx).
export default function useNearScreen() {
  const ref = useRef(null)
  // нет IntersectionObserver (очень старый браузер) — грузим сразу
  const [near, setNear] = useState(() => typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    const el = ref.current
    if (!el || near) return
    const io = new IntersectionObserver(
      ([e]) => { if (e.isIntersecting) { setNear(true); io.disconnect() } },
      { root: el.closest('[data-lazy-root]'), rootMargin: '400px 0px' },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [near])
  return [ref, near]
}
