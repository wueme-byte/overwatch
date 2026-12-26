import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import HomeCard from './HomeCard'
import useOpening from '../useOpening'

/* Карусель карточек главной и точки под ней. Состояние и жест — useCarousel.js, size — размеры экрана. */
export default function Carousel({ cards, size, active, setActive, dragOffset, isTouching, boxRef, touch }) {
  const navigate = useNavigate()
  const { opening, open } = useOpening(active, navigate)
  useEffect(() => { cards[active].prepare?.() }, [cards, active])      // карточка в центре — данные её экрана грузим заранее
  const positionOf = i => {
    if (i === active) return 'active'
    return i === (active + 1) % cards.length ? 'next' : 'prev'
  }
  return (
    <div style={{ position: 'relative', zIndex: 1, height: size.dots + size.card, '--card-h': `${size.card}px`, '--card-visual': size.visual }}>
      {/* Окно карусели обрезает свечение карточки (overflow: hidden). Чтобы сверху
          не было ровной линии среза: окно на 40px выше (карточка на прежнем месте),
          а края окна растворяются маской — свечение гаснет плавно, как внизу. */}
      <div ref={boxRef} style={{
        position: 'absolute', top: -70, left: 0, right: 0, height: 110 + size.card, paddingTop: 50,
        perspective: '1000px', perspectiveOrigin: '50% 50%',
        overflow: 'hidden', touchAction: 'pan-y',
        WebkitMaskImage: 'linear-gradient(to bottom, transparent 0, #000 44px, #000 calc(100% - 44px), transparent 100%)',
        maskImage: 'linear-gradient(to bottom, transparent 0, #000 44px, #000 calc(100% - 44px), transparent 100%)',
      }}
        {...touch}
      >
        {cards.map((card, i) => (
          <HomeCard
            key={card.id}
            card={card}
            position={positionOf(i)}
            dragOffset={dragOffset}
            isTouching={isTouching}
            opening={opening === card.id}
            onClick={() => (i === active ? open(card) : setActive(i))}
          />
        ))}
      </div>

      {/* dots */}
      <div style={{ display: 'flex', justifyContent: 'center', gap: 6, position: 'absolute', bottom: 0, left: 0, right: 0 }}>
        {cards.map((_, i) => (
          <div key={i} onClick={() => setActive(i)} style={{
            width: i === active ? 20 : 6, height: 6,
            borderRadius: 3,
            background: i === active ? cards[active].color2 : 'rgba(255,255,255,0.15)',
            transition: 'all 0.4s cubic-bezier(0.34,1.56,0.64,1)',
            cursor: 'pointer',
          }}/>
        ))}
      </div>
    </div>
  )
}
