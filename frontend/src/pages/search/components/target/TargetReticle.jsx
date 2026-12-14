import { HOLD_MS } from './useTargetPress'

// Прицел, который сходится на карточке, пока держишь палец (14.12.2026).
// Рисуется поверх списка (позиция — от карточки в прокручиваемом списке); четыре красных уголка
// съезжаются к углам карточки за HOLD_MS, в центре сжимается круг прицела.
export default function TargetReticle({ el }) {
  if (!el) return null
  const top = el.offsetTop, left = el.offsetLeft, w = el.offsetWidth, h = el.offsetHeight
  return (
    <div className="tg-ret" style={{ top, left, width: w, height: h, '--hold': `${HOLD_MS}ms` }} aria-hidden="true">
      <i className="tg-c a" /><i className="tg-c b" /><i className="tg-c c" /><i className="tg-c d" />
      <i className="tg-ring" />
    </div>
  )
}
