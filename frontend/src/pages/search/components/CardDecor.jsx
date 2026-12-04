// Оформление карточки лота: узор маркета, бейдж маркета, сияние Best Price.
// (04.12.2026: вынесено из ListingCard.jsx без изменений.)
import { MARKETS, PILL, button3d } from './cardLook'

export function MarketPattern({ pattern }) {
  if (!pattern) return null
  const { src, size, opacity, brick } = pattern
  // Один плоский слой размером с карточку. Раньше узор был отдельным повёрнутым
  // слоем в 2–3 раза больше карточки — на iPhone (WebKit) 15 таких слоёв
  // переполняли память отрисовки, и низ списка пропадал до прокрутки.
  // Наклон фигурок теперь «впечён» в сами картинки (portals/mrkt-pattern.png).
  return (
    <div aria-hidden style={{
      position: 'absolute', inset: 0,
      pointerEvents: 'none',
      opacity,
      // адрес в кавычках: маленькие SVG сборщик встраивает прямо в код (data:…),
      // а скобки внутри них, например rotate(…), без кавычек ломают url(…)
      backgroundImage: brick ? `url("${src}"), url("${src}")` : `url("${src}")`,
      backgroundSize: `${size}px ${size}px`,
      backgroundPosition: brick ? `0 0, ${size / 2}px ${size / 2}px` : '0 0',
      backgroundRepeat: 'repeat',
      // узор виден в середине и растворяется к имени и к цене
      WebkitMaskImage: 'linear-gradient(90deg, transparent 18%, #000 42%, #000 58%, transparent 80%)',
      maskImage: 'linear-gradient(90deg, transparent 18%, #000 42%, #000 58%, transparent 80%)',
    }} />
  )
}

export function MarketBadge({ name }) {
  const m = MARKETS[name] || MARKETS.GetGems
  return (
    <span style={{
      ...PILL,
      ...button3d(m.badge),
      color: m.badge.color,
      fontWeight: m.bold ? 800 : 600,
      letterSpacing: m.bold ? '0.3px' : 0,
    }}>
      {m.logo && <img src={m.logo} alt="" style={{ height: 10, width: 'auto', display: 'block' }} />}
      {name}
    </span>
  )
}

// Карточка с лучшей ценой: свой фон (глубокий фиолетовый, свечение за ценой,
// искорки), узор маркета на ней не показывается. Раз в несколько секунд —
// мягкий блик, как по глянцу. Вернуть старый вид: вместо <BestGlow /> — null.
const BEST_KEYFRAMES = `
@keyframes ow-best-shine {
  0%   { transform: translateX(-160%) skewX(-20deg); }
  35%  { transform: translateX(360%)  skewX(-20deg); }
  100% { transform: translateX(360%)  skewX(-20deg); }
}
@media (prefers-reduced-motion: reduce) { .ow-best-shine { animation: none !important; opacity: 0; } }
`

// плитка с тремя четырёхлучевыми звёздочками разного размера
const star = (x, y, r, o) =>
  `<path d='M${x} ${y - r}Q${x} ${y} ${x + r} ${y}Q${x} ${y} ${x} ${y + r}Q${x} ${y} ${x - r} ${y}Q${x} ${y} ${x} ${y - r}Z' fill='%23ddd6fe' fill-opacity='${o}'/>`
const SPARKLES = `data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='64' height='40'>${
  star(10, 9, 4, 0.55) + star(40, 26, 5.5, 0.7) + star(56, 6, 2.5, 0.45) + star(24, 34, 2, 0.4)
}</svg>`

export function BestGlow() {
  return (
    <>
      <style>{BEST_KEYFRAMES}</style>
      {/* глубокий фиолетовый + свечение за ценой */}
      <div aria-hidden style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        background: [
          'radial-gradient(70% 140% at 88% 50%, rgba(167,139,250,0.30) 0%, rgba(167,139,250,0) 60%)',
          'linear-gradient(135deg, rgba(91,33,182,0.38) 0%, rgba(76,29,149,0.18) 55%, rgba(46,16,101,0.30) 100%)',
        ].join(', '),
      }} />
      {/* искорки ✦ вместо персонажей маркета — в середине, к краям растворяются */}
      <div aria-hidden style={{
        position: 'absolute', inset: 0, pointerEvents: 'none',
        backgroundImage: `url("${SPARKLES}")`,
        backgroundSize: '64px 40px',
        opacity: 0.55,
        WebkitMaskImage: 'linear-gradient(90deg, transparent 15%, #000 40%, #000 62%, transparent 85%)',
        maskImage: 'linear-gradient(90deg, transparent 15%, #000 40%, #000 62%, transparent 85%)',
      }} />
      {/* блик */}
      <div aria-hidden className="ow-best-shine" style={{
        position: 'absolute', top: '-20%', bottom: '-20%', left: 0,
        width: '28%',
        pointerEvents: 'none',
        background: 'linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(221,214,254,0.16) 50%, rgba(255,255,255,0) 100%)',
        animation: 'ow-best-shine 4.5s ease-in-out 1s infinite',
        transform: 'translateX(-160%) skewX(-20deg)',
      }} />
    </>
  )
}
