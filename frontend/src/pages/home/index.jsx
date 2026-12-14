import { useState, useRef, useEffect } from 'react'
import { useNavigate, useMatch, Outlet } from 'react-router-dom'
import HomeCard from './components/HomeCard'
import NetworkLines from './components/NetworkLines'
import ShimmerTitle from './components/ShimmerTitle'
import HqEntry from './components/HqEntry'
import Radar from './components/Radar'
import { SearchVisual, ThemesVisual } from './components/CardVisuals'
import EquipmentVisual from './components/EquipmentVisual'
import { SearchIcon, TerminalIcon, ThemeIcon } from './components/HomeIcons'
import { fetchHq } from '../../api/hq'
import { isAdmin } from '../../api/access'

/* ── data ───────────────────────────────────────────────── */
const cards = [
  {
    id: 'search', title: 'Search', path: '/search',
    description: 'Find the best price across the entire Telegram ecosystem',
    icon: <SearchIcon />, tag: 'Collection · Model · Price',
    color2: '#a78bfa',
    bg: 'linear-gradient(145deg, #110822 0%, #0d0520 60%, #080410 100%)',
    border: 'rgba(139,92,246,0.25)',
    glow: 'rgba(109,40,217,0.35)',
    visual: <SearchVisual />,
  },
  {
    // 10.12.2026: новая карточка посередине, между Search и Themes. Янтарная «консоль»
    id: 'equipment', title: 'Equipment', path: '/equipment',
    description: 'Your console that watches every market 24/7 and pings you in Telegram',
    icon: <TerminalIcon />, tag: 'Sniper · Arbitrage · Alerts',
    color2: '#ffb547',
    bg: 'linear-gradient(145deg, #1a1004 0%, #120b03 60%, #0a0602 100%)',
    border: 'rgba(255,181,71,0.25)',
    glow: 'rgba(200,120,20,0.35)',
    visual: <EquipmentVisual />,
  },
  {
    id: 'themes', title: 'Themes', path: '/themes',
    description: 'Curated gift sets grouped by topic — BTC, Pokemon, America and more',
    icon: <ThemeIcon />, tag: 'BTC · Pokemon · America · Ladybug',
    color2: '#38bdf8',
    bg: 'linear-gradient(145deg, #041422 0%, #030e1a 60%, #020810 100%)',
    border: 'rgba(56,189,248,0.2)',
    glow: 'rgba(3,105,161,0.35)',
    visual: <ThemesVisual />,
  },
]

/* ── styles ─────────────────────────────────────────────── */
/* ── размеры: обычная главная и компактная для невысоких экранов ── */
const SHORT_SCREEN = '(max-height: 759px)'
// 12.12: на 390×844 (iPhone 12–14 в Telegram) главная была выше экрана на ~40px — плашка Portfolio
// стояла у самого края, строка маркетов под ней не влезала. Верх чуть плотнее — всё помещается,
// плашка поднялась. Было: heroTop 60, divider 28, card 320, dots 50
// entry — отступ от точек карусели до плашки Portfolio: плашка стоит сразу под каруселью, а не
// прижата к низу экрана (12.12: на высоких экранах между ними была пустота), вниз уходит только
// строка маркетов
const REGULAR = { heroTop: 50, radar: 1, live: 16, divider: 22, card: 306, dots: 42, visual: 1, entry: 28 }
const COMPACT = { heroTop: 48, radar: 0.54, live: 10, divider: 12, card: 250, dots: 30, visual: 0.72, entry: 8 }

// Свет выбранной карточки на плашке Portfolio (12.12, вариант «едва заметно»): цвет — color2
// карточки; пока карусель тянут пальцем, он перетекает к соседней по мере сдвига
const LIGHT_A = 0.35
const rgbOf = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
function cardLight(active, dragOffset) {
  const from = rgbOf(cards[active].color2)
  if (!dragOffset) return { rgb: from, a: LIGHT_A }
  const n = cards.length
  const to = rgbOf(cards[(active + (dragOffset < 0 ? 1 : n - 1)) % n].color2)
  // соседняя карточка встаёт в центр, когда сдвиг ≈ 68% её ширины (HomeCard: translateX 68%)
  const t = Math.min(Math.abs(dragOffset) / (0.68 * (window.innerWidth - 48)), 1)
  return { rgb: from.map((c, i) => Math.round(c + (to[i] - c) * t)), a: LIGHT_A, live: true }
}

/* ── component ──────────────────────────────────────────── */
export default function Home() {
  const navigate = useNavigate()
  const [active, setActive] = useState(0)
  const [dragOffset, setDragOffset] = useState(0)
  const [isTouching, setIsTouching] = useState(false)
  const touchStartX = useRef(null)
  const touchStartY = useRef(null)
  const isDragging = useRef(false)
  const gesture = useRef(null)      // направление жеста, решается один раз: 'x' — карусель, 'y' — страница
  const carouselRef = useRef(null)
  // Невысокий экран (iPhone 7/SE в Telegram ≈ 640px): компактная главная — радар меньше,
  // карточка ниже, отступы плотнее, чтобы плашка Portfolio была видна без прокрутки (09.12.2026)
  const [short, setShort] = useState(() => window.matchMedia(SHORT_SCREEN).matches)
  useEffect(() => {
    const mq = window.matchMedia(SHORT_SCREEN)
    const on = () => setShort(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  const L = short ? COMPACT : REGULAR
  // Вход в Portfolio. 14.12 (владелец: область появлялась позже остального): в Telegram показываем
  // его сразу — Portfolio открыт всем, у кого есть подпись Telegram; данные грузятся в фоне, а если
  // нажать раньше, ожидание закроют скан отпечатка и «DECRYPTING…» в самом Portfolio. Прячем, только
  // если сервер отказал (401/403). Вне Telegram подписи нет — входа нет, как раньше.
  const [hqOpen, setHqOpen] = useState(() => !!window.Telegram?.WebApp?.initData)

  useEffect(() => {
    let alive = true
    fetchHq().then(() => alive && setHqOpen(true)).catch(e => {
      if (alive && (e.status === 401 || e.status === 403)) setHqOpen(false)
    })
    return () => { alive = false }
  }, [])

  // Пока открыт штаб, главная под ним не видна — прячем её, когда штаб раскрылся,
  // чтобы её анимации не грели телефон зря
  const inHq = !!useMatch('/hq')
  const [hidden, setHidden] = useState(false)
  useEffect(() => {
    if (!inHq) return
    const t = setTimeout(() => setHidden(true), 1100)
    return () => { clearTimeout(t); setHidden(false) }
  }, [inHq])

  // Палец по карточке вверх-вниз листает страницу (на маленьких экранах она не влезает),
  // вбок — переключает карточки. Раньше карусель гасила любое движение, и страницу
  // можно было листать только мимо карточек (07.12.2026, iPhone 7).
  // Отменяем прокрутку, только когда жест уже признан горизонтальным.
  useEffect(() => {
    const el = carouselRef.current
    if (!el) return
    const handler = e => {
      if (gesture.current === 'x') e.preventDefault()
    }
    el.addEventListener('touchmove', handler, { passive: false })
    return () => el.removeEventListener('touchmove', handler)
  }, [])

  const next = () => setActive(i => (i + 1) % cards.length)
  const prev = () => setActive(i => (i - 1 + cards.length) % cards.length)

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

  const getPos = (i) => {
    if (i === active) return 'active'
    if (i === (active + 1) % cards.length) return 'next'
    return 'prev'
  }

  return (
    <>
    <div style={{ background: '#080808', minHeight: 'var(--tg-viewport-stable-height, 100vh)', display: 'flex', flexDirection: 'column', position: 'relative', overflowX: 'hidden', visibility: hidden ? 'hidden' : undefined }}>

        <NetworkLines/>

        {/* экран состояния сервера — кнопку видит только владелец (api/access.js → isAdmin) */}
        {isAdmin() && (
          <button onClick={() => navigate('/status')} aria-label="Состояние сервера" style={{
            position: 'absolute', top: 'calc(var(--tg-top) + 10px)', right: 10, zIndex: 5,
            width: 44, height: 44, display: 'grid', placeItems: 'center', background: 'none', border: 0, padding: 0, cursor: 'pointer',
          }}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#a78bfa" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true" style={{ opacity: 0.75 }}>
              <circle cx="12" cy="12" r="9.5" /><path d="M12 11v6" /><circle cx="12" cy="7.6" r="0.6" fill="#a78bfa" />
            </svg>
          </button>
        )}

        {/* ── ambient orbs ── */}
        <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', overflow: 'hidden' }}>
          <div className="orb-a" style={{
            position: 'absolute', top: '-10%', left: '-10%',
            width: 320, height: 320, borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(109,40,217,0.18) 0%, transparent 70%)',
          }}/>
          <div className="orb-b" style={{
            position: 'absolute', bottom: '5%', right: '-15%',
            width: 280, height: 280, borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(3,105,161,0.14) 0%, transparent 70%)',
          }}/>
        </div>

        {/* ── dot grid ── */}
        <div style={{
          position: 'absolute', inset: 0, pointerEvents: 'none',
          backgroundImage: 'radial-gradient(rgba(255,255,255,0.025) 1px, transparent 1px)',
          backgroundSize: '20px 20px',
        }}/>

        {/* ── hero ── */}
        <div style={{ padding: `${L.heroTop}px 24px 0`, display: 'flex', flexDirection: 'column', alignItems: 'center', position: 'relative', zIndex: 1 }}>

          {/* радар рисуется в 180px; на невысоком экране — уменьшенная копия */}
          <div style={{ width: 180 * L.radar, height: 160 * L.radar }}>
            <div style={{ transform: `scale(${L.radar})`, transformOrigin: 'top left' }}><Radar/></div>
          </div>

          <ShimmerTitle style={{ fontSize: 28, fontWeight: 800, letterSpacing: '-0.6px', margin: 0, lineHeight: 1 }}>
            Overwatch
          </ShimmerTitle>
          <p style={{ fontSize: 11, color: '#3f3f46', marginTop: 8, letterSpacing: '0.14em', fontWeight: 500 }}>
            TELEGRAM GIFT LISTINGS
          </p>

          {/* live badge */}
          <div style={{
            marginTop: L.live, display: 'flex', alignItems: 'center', gap: 6,
            background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)',
            borderRadius: 100, padding: '5px 12px',
          }}>
            <div style={{ width: 6, height: 6, borderRadius: '50%', background: '#4ade80', boxShadow: '0 0 6px #4ade80' }}/>
            <span style={{ fontSize: 11, color: '#52525b', letterSpacing: '0.05em' }}>LIVE</span>
          </div>
        </div>

        {/* ── divider ── */}
        <div style={{ height: 1, background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.06), transparent)', margin: `${L.divider}px 24px` }}/>

        {/* ── 3D carousel + dots ── */}
        <div style={{ position: 'relative', zIndex: 1, height: L.dots + L.card, '--card-h': `${L.card}px`, '--card-visual': L.visual }}>
          {/* Окно карусели обрезает свечение карточки (overflow: hidden). Чтобы сверху
              не было ровной линии среза: окно на 40px выше (карточка на прежнем месте),
              а края окна растворяются маской — свечение гаснет плавно, как внизу. */}
          <div ref={carouselRef} style={{
            position: 'absolute', top: -70, left: 0, right: 0, height: 110 + L.card, paddingTop: 50,
            perspective: '1000px', perspectiveOrigin: '50% 50%',
            overflow: 'hidden', touchAction: 'pan-y',
            WebkitMaskImage: 'linear-gradient(to bottom, transparent 0, #000 44px, #000 calc(100% - 44px), transparent 100%)',
            maskImage: 'linear-gradient(to bottom, transparent 0, #000 44px, #000 calc(100% - 44px), transparent 100%)',
          }}
            onTouchStart={onTouchStart}
            onTouchMove={onTouchMove}
            onTouchEnd={onTouchEnd}
            onTouchCancel={onTouchCancel}
          >
            {cards.map((card, i) => (
              <HomeCard
                key={card.id}
                card={card}
                position={getPos(i)}
                dragOffset={dragOffset}
                isTouching={isTouching}
                onClick={() => {
                  if (getPos(i) === 'active') navigate(card.path)
                  else if (getPos(i) === 'next') next()
                  else prev()
                }}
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

        {/* ── вход в Portfolio: сразу под каруселью; ширина — как у карточки Search (100vw − 48px) ── */}
        {hqOpen && (
          <div style={{ padding: `${L.entry}px 24px 0`, position: 'relative', zIndex: 1 }}><HqEntry light={cardLight(active, dragOffset)}/></div>
        )}

        {/* ── footer: строка маркетов — у низа экрана ── */}
        <div style={{ marginTop: 'auto', padding: '14px 24px 24px', textAlign: 'center', position: 'relative', zIndex: 1 }}>
          <div style={{ fontSize: 10, color: '#27272a', letterSpacing: '0.1em', fontWeight: 600 }}>
            GETGEMS · FRAGMENT · MRKT · PORTALS
          </div>
        </div>

    </div>
    <Outlet context={{ showHome: () => setHidden(false) }}/>
    </>
  )
}
