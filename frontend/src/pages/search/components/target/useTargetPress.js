import { useCallback, useEffect, useRef, useState } from 'react'

// Долгое нажатие на карточку лота в Search → TARGET (14.12.2026).
// Два этапа: сначала WAIT_MS ничего не видно — если за это время палец сдвинулся или список поехал,
// это прокрутка, и прицел даже не показывается (14.12: при обычной прокрутке карточки краснели).
// Палец стоит — прицел сходится HOLD_MS (TargetReticle), вибрация, onLock(адрес).
// Палец сдвинулся больше MOVE_PX, список прокрутился или палец отпущен раньше — отмена.
// После захвата клик по карточке гасим: иначе отпущенный палец открыл бы маркет.
export const HOLD_MS = 500
const WAIT_MS = 250
const MOVE_PX = 6

export function useTargetPress({ enabled, onLock }) {
  const [press, setPress] = useState(null)      // { addr, el } — идёт нажатие
  const timer = useRef(null)
  const start = useRef(null)
  const swallow = useRef(false)

  const cancel = useCallback(() => {
    clearTimeout(timer.current)
    timer.current = null
    start.current = null
    setPress(null)
  }, [])

  useEffect(() => () => clearTimeout(timer.current), [])

  const onPointerDown = e => {
    if (!enabled || e.button > 0) return
    const el = e.target.closest?.('[data-addr]')
    if (!el || e.target.closest('[data-no-target]')) return       // глазик и бейджи — свои нажатия
    const addr = el.getAttribute('data-addr')
    start.current = { x: e.clientX, y: e.clientY }
    clearTimeout(timer.current)
    timer.current = setTimeout(() => {             // палец постоял — теперь показываем прицел
      setPress({ addr, el })
      timer.current = setTimeout(() => {
        timer.current = null
        start.current = null
        swallow.current = true
        try { window.Telegram?.WebApp?.HapticFeedback?.impactOccurred('heavy') } catch { /* без вибро */ }
        try { navigator.vibrate?.(30) } catch { /* без вибро */ }
        setPress(null)
        onLock(addr, el)
      }, HOLD_MS)
    }, WAIT_MS)
  }
  const onPointerMove = e => {
    if (!start.current) return
    if (Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) > MOVE_PX) cancel()
  }
  const onClickCapture = e => {
    if (swallow.current) { swallow.current = false; e.preventDefault(); e.stopPropagation() }
  }
  // iPhone: долгое нажатие на ссылку открывает своё меню — его не нужно
  const onContextMenu = e => { if (enabled && e.target.closest?.('[data-addr]')) e.preventDefault() }

  return {
    press,
    // onScroll — список поехал (на iPhone при прокрутке pointermove может и не прийти): отмена
    handlers: { onPointerDown, onPointerMove, onPointerUp: cancel, onPointerCancel: cancel, onScroll: cancel,
                onClickCapture, onContextMenu },
  }
}
