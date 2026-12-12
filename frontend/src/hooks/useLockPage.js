import { useEffect } from 'react'

// Страница-«экран» поверх всего (Portfolio, Equipment) не должна тянуться пальцем на iPhone:
// когда внутренний список упирается в край, iOS тянет пружиной весь документ — и экран со
// стрелкой «назад» уезжает вниз (Portfolio 09.12, Equipment 12.12). Пока экран открыт, документ
// под ним прибит (body fixed), отскок выключен; при выходе прокрутка — на прежнем месте.
// Свайп Telegram «свернуть вниз» выключен для всего приложения при запуске (main.jsx).
export default function useLockPage() {
  useEffect(() => {
    const y = window.scrollY, b = document.body.style, h = document.documentElement.style
    const prev = { position: b.position, top: b.top, width: b.width, overflow: b.overflow, overscroll: h.overscrollBehavior }
    Object.assign(b, { position: 'fixed', top: `-${y}px`, width: '100%', overflow: 'hidden' })
    h.overscrollBehavior = 'none'
    return () => {
      Object.assign(b, { position: prev.position, top: prev.top, width: prev.width, overflow: prev.overflow })
      h.overscrollBehavior = prev.overscroll
      window.scrollTo(0, y)
    }
  }, [])
}
