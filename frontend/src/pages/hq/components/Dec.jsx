import { useEffect, useRef } from 'react'

/* Текст, который «расшифровывается» на глазах: сначала случайные знаки,
   потом слева направо проступает настоящий. Пишем прямо в DOM, без перерисовок React. */
const CH = 'ABCDEFGHJKLMNPQRSTUVWXYZ0123456789#%&@'
const scramble = s => s.replace(/[^\s·.,]/g, () => CH[Math.random() * CH.length | 0])
const DURATION = 650

export default function Dec({ text, delay = 0, className, style }) {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = text; return }
    el.textContent = scramble(text)
    let raf = 0
    const timer = setTimeout(() => {
      const t0 = performance.now()
      const step = t => {
        const k = Math.min(1, (t - t0) / DURATION), n = Math.floor(k * text.length)
        el.textContent = text.slice(0, n) + scramble(text.slice(n))
        if (k < 1) raf = requestAnimationFrame(step)
      }
      raf = requestAnimationFrame(step)
    }, delay)
    return () => { clearTimeout(timer); cancelAnimationFrame(raf) }
  }, [text, delay])

  return <span ref={ref} className={className} style={style}>{text}</span>
}
