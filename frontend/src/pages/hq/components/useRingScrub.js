import { useEffect, useRef } from 'react'

/* Ведение пальцем по кольцу (AssetRing): начатое на кольце или орбите выбирает кусок под пальцем,
   с вибрацией на каждом переходе; касание мимо кольца — обычная прокрутка страницы.
   ranges — [начало, конец, ключ] по длине кольца C; c — центр, R — радиус, W — толщина. */
export default function useRingScrub({ c, R, W, C, ranges, onSelect }) {
  // ведение пальцем: угол касания → кусок под ним
  const boxRef = useRef(null)
  const scrub = useRef(null)          // { last, moved } пока палец ведёт по кольцу
  const pick = (e, start) => {
    const b = boxRef.current.getBoundingClientRect()
    const dx = e.clientX - b.left - c, dy = e.clientY - b.top - c, r = Math.hypot(dx, dy)
    if (start && (r < R - W / 2 - 8 || r > R + W / 2 + 46)) return null
    const pos = ((Math.atan2(dx, -dy) + 2 * Math.PI) % (2 * Math.PI)) / (2 * Math.PI) * C
    return ranges.find(([f, t]) => pos >= f && pos < t)?.[2] ?? null
  }
  const onDown = e => {
    const k = pick(e, true)
    scrub.current = k ? { last: k, moved: false, x: e.clientX, y: e.clientY } : null
  }
  const onMove = e => {
    const st = scrub.current
    if (!st) return
    if (!st.moved && Math.hypot(e.clientX - st.x, e.clientY - st.y) < 6) return
    st.moved = true
    const k = pick(e, false)
    if (k && k !== st.last) {
      st.last = k
      onSelect(k)
      try { window.Telegram?.WebApp?.HapticFeedback?.selectionChanged() } catch { /* без вибро */ }
    }
  }
  const onUp = () => { setTimeout(() => { scrub.current = null }, 0) }
  // после ведения пальцем не считать отпускание тапом (иначе снимет выбор)
  const onClickCapture = e => { if (scrub.current?.moved) { e.stopPropagation(); e.preventDefault() } }
  useEffect(() => {
    const el = boxRef.current
    // пока палец ведёт по кольцу — страница не прокручивается
    const block = e => { if (scrub.current?.moved || (scrub.current && e.cancelable)) e.preventDefault() }
    el.addEventListener('touchmove', block, { passive: false })
    return () => el.removeEventListener('touchmove', block)
  }, [])

  return { boxRef, handlers: { onPointerDown: onDown, onPointerMove: onMove, onPointerUp: onUp, onPointerCancel: onUp, onClickCapture } }
}
