import { useState, useEffect } from 'react'
import { useNavigate, useMatch, Outlet } from 'react-router-dom'
import Backdrop from './components/Backdrop'
import Carousel from './components/Carousel'
import Hero from './components/Hero'
import NetworkLines from './components/NetworkLines'
import HqEntry from './components/HqEntry'
import { SearchVisual, ThemesVisual } from './components/CardVisuals'
import EquipmentVisual from './components/EquipmentVisual'
import { SearchIcon, TerminalIcon, ThemeIcon } from './components/HomeIcons'
import useCarousel from './useCarousel'
import preloadEquipment from '../equipment/preload'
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
    icon: <TerminalIcon />, tag: 'Alerts · Arbitrage · Rares',
    color2: '#ffb547',
    bg: 'linear-gradient(145deg, #1a1004 0%, #120b03 60%, #0a0602 100%)',
    border: 'rgba(255,181,71,0.25)',
    glow: 'rgba(200,120,20,0.35)',
    visual: <EquipmentVisual />,
    prepare: preloadEquipment,      // курсор в >_ мигает, пока грузятся данные (useOpening.js)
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
  const { active, setActive, dragOffset, isTouching, boxRef, touch } = useCarousel(cards.length)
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

        <Backdrop />

        <Hero size={L} />

        {/* ── divider ── */}
        <div style={{ height: 1, background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.06), transparent)', margin: `${L.divider}px 24px` }}/>

        <Carousel cards={cards} size={L} active={active} setActive={setActive} dragOffset={dragOffset}
          isTouching={isTouching} boxRef={boxRef} touch={touch} />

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
