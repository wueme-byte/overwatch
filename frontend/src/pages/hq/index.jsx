import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useOutletContext } from 'react-router-dom'
import '@fontsource/chakra-petch/latin-700.css'
import '@fontsource/jetbrains-mono/latin-500.css'
import '@fontsource/jetbrains-mono/latin-700.css'
import { fetchHq, tgAgent } from '../../api/hq'
import AssetRing from './components/AssetRing'
import { Weapon, Slots } from './components/Loadout'
import { TOOLS } from './components/tools'
import Dec from './components/Dec'
import GiftList from './components/GiftList'
import Intel from './components/Intel'
import Overwatches from './components/Overwatches'
import { collectionSlices, giftColor } from './fmt'
import './hq.css'

/* Штаб (бета) — досье агента, вариант «Прицел и слоты» (утверждён 09.12.2026).
   Вход — тап по отпечатку на главной (pages/home/components/HqEntry): штаб раскрывается
   кругом из точки отпечатка, текст расшифровывается.
   Настоящее: подарки из профиля, их сумма по флору и изменение за неделю (hq.py).
   Заглушка: оружейная (Loadout) — инструментов пока нет. */

const REVEAL_MS = 1000
const CLOSE_MS = 450

// фон — линии отпечатка, разросшиеся на весь экран из точки входа
function Contours({ x, y }) {
  return (
    <svg className="hq-cnt" aria-hidden="true">
      <g fill="none" stroke="rgba(52,224,122,.07)" strokeWidth="1.4">
        {Array.from({ length: 30 }, (_, i) => (
          <ellipse key={i} cx={x} cy={y} rx={22 + i * 26} ry={26 + i * 30}
            strokeDasharray={`${140 + i * 9} ${12 + i % 4 * 6}`} transform={`rotate(${8 - i % 3 * 3} ${x} ${y})`} />
        ))}
      </g>
    </svg>
  )
}

export default function Hq() {
  const navigate = useNavigate()
  const location = useLocation()
  const rootRef = useRef(null)
  const scrollRef = useRef(null)
  const [data, setData] = useState(null)
  const [failed, setFailed] = useState(false)
  const [picked, setPicked] = useState(null)      // выбранная коллекция на кольце
  const [slot, setSlot] = useState(0)
  const [sheet, setSheet] = useState(null)        // 'list' | 'info' — лист поверх штаба
  const [mode, setMode] = useState('value')       // кольцо по стоимости или по количеству
  const agent = tgAgent()
  const { showHome } = useOutletContext() || {}
  const closing = useRef(false)

  const vw = window.innerWidth, vh = window.innerHeight
  const origin = location.state?.origin || { x: vw - 54, y: vh - 64 }
  const animate = !!location.state?.origin && !window.matchMedia('(prefers-reduced-motion: reduce)').matches

  // Пока открыт кабинет, его нельзя «утащить» пальцем (09.12, iPhone): страница под ним
  // (главная) зафиксирована — iOS не таскает её пружиной при упоре в край. При выходе
  // прокрутка главной — на прежнем месте. Свайп Telegram «свернуть вниз» выключен для
  // всего приложения сразу при запуске (main.jsx, 10.12).
  useEffect(() => {
    const y = window.scrollY, b = document.body.style
    const prev = { position: b.position, top: b.top, width: b.width, overflow: b.overflow }
    Object.assign(b, { position: 'fixed', top: `-${y}px`, width: '100%', overflow: 'hidden' })
    return () => {
      Object.assign(b, prev)
      window.scrollTo(0, y)
    }
  }, [])

  useEffect(() => {
    let alive = true
    fetchHq()
      .then(d => alive && setData(d))
      .catch(e => {
        if (!alive) return
        if (e.status === 401 || e.status === 403) navigate('/', { replace: true })
        else setFailed(true)
      })
    return () => { alive = false }
  }, [navigate])

  // раскрытие кругом из отпечатка: старт — круг 0, на следующем кадре — на весь экран
  useLayoutEffect(() => {
    const el = rootRef.current
    if (!el || !animate) return
    const at = `at ${origin.x}px ${origin.y}px`
    el.style.clipPath = `circle(0px ${at})`
    const raf = requestAnimationFrame(() => requestAnimationFrame(() => {
      el.style.transition = `clip-path ${REVEAL_MS}ms cubic-bezier(.6,0,.3,1)`
      el.style.clipPath = `circle(${Math.hypot(vw, vh) + 40}px ${at})`
    }))
    const done = setTimeout(() => { el.style.clipPath = ''; el.style.transition = '' }, REVEAL_MS + 100)
    return () => { cancelAnimationFrame(raf); clearTimeout(done) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const leave = () => (location.key === 'default' ? navigate('/', { replace: true }) : navigate(-1))

  // назад — штаб сворачивается кругом обратно в отпечаток
  const back = () => {
    if (closing.current) return
    closing.current = true
    const el = rootRef.current
    showHome?.()
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return leave()
    const at = `at ${origin.x}px ${origin.y}px`
    el.style.transition = ''
    el.style.clipPath = `circle(${Math.hypot(vw, vh) + 40}px ${at})`
    requestAnimationFrame(() => {
      el.style.transition = `clip-path ${CLOSE_MS}ms cubic-bezier(.5,0,.8,.4)`
      el.style.clipPath = `circle(0px ${at})`
    })
    setTimeout(leave, CLOSE_MS)
  }

  // в Equipment и обратно (10.12): пришли оттуда — просто возвращаемся, чтобы «Назад» не ходил по кругу
  const openEquipment = () => (location.state?.from === 'equipment'
    ? navigate(-1) : navigate('/equipment', { state: { from: 'hq' } }))

  const priced = (data?.gifts || []).filter(g => g.floor_ton)
  const slices = collectionSlices(priced)
  // цвет коллекции — один на кольце и в списке
  const colors = new Map(slices.map((s, i) => [s.key, giftColor(s.top, i)]))
  const ringSize = Math.min(vw, 380)

  return (
    <div className="hq" ref={rootRef}>
      <Contours x={origin.x} y={origin.y} />
      {animate && <div className="hq-wave" style={{ left: origin.x, top: origin.y }} />}

      <div className="hq-in" ref={scrollRef}>
        <div className="hq-top">
          <button className="hq-back app back-btn" onClick={back} aria-label="Back">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
              <polyline points="15 18 9 12 15 6" />
            </svg>
          </button>
          <b className="hq-cp"><Dec text="PORTFOLIO" delay={250} /></b>
          <span className="hq-un">{agent.username}</span>
        </div>

        {data ? (
          <>
            {/* переключатель-«капсула»: подложка переезжает под выбранное слово */}
            <div className="hq-mode-wrap">
              <div className="hq-mode" role="group" aria-label="Ring by" data-mode={mode}>
                <i className="hq-mode-thumb" aria-hidden="true" />
                {['value', 'count'].map(m => (
                  <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{m.toUpperCase()}</button>
                ))}
              </div>
            </div>
            <div className="hq-ringwrap">
              <AssetRing size={ringSize} slices={slices} colors={colors} mode={mode} tonUsd={data.ton_usd} regular={data.regular} total={data.total_ton}
                change={data.change} count={data.gifts.length} series={data.series}
                selected={picked} onSelect={setPicked} />
            </div>
            {data.gifts.length > 0 && (
              <div className="hq-plates">
                <button className="hq-plate" onClick={() => setSheet('list')}>
                  <b><Dec text="ALL GIFTS" delay={1300} /></b><small><Dec text={`${data.gifts.length} NFT · ${slices.length} COLLECTIONS`} delay={1400} /></small>
                </button>
                <button className="hq-plate" onClick={() => setSheet('info')}>
                  <b><Dec text="STATS" delay={1350} /></b><small><Dec text="TOP · AVERAGE · WEEK" delay={1450} /></small>
                </button>
              </div>
            )}
            {data.gifts.length === 0 && (
              <p className="hq-empty">Only gifts shown on your Telegram profile are visible here.</p>
            )}
          </>
        ) : (
          <div className="hq-load" style={{ height: ringSize }}>
            <span className="hq-lb">{failed ? 'CONNECTION LOST · TRY AGAIN LATER' : 'DECRYPTING…'}</span>
          </div>
        )}

        {/* твои оверватчи — над оружейной (11.12) */}
        <Overwatches onOpenEquipment={openEquipment} onOpenSearch={() => navigate('/search')} />

        <div className="hq-sh">
          <Dec className="hq-lb" text="EQUIPMENT" delay={1500} />
          <button className="hq-go" onClick={openEquipment}><Dec text="OPEN ›" delay={1550} /></button>
        </div>
        <Weapon t={TOOLS[slot]} />
        <Slots selected={slot} onSelect={setSlot} />
      </div>

      {/* листы поверх штаба: весь список (тап — закрыть и показать на кольце) и сводка */}
      {data && (
        <div className={`hqs${sheet ? ' on' : ''}`} aria-hidden={!sheet}>
          <div className="hqs-top">
            <span className="hq-lb">{sheet === 'info' ? 'STATS' : `ALL GIFTS · ${data.gifts.length} NFT`}</span>
            <button className="hq-back" onClick={() => setSheet(null)} aria-label="Close">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </div>
          <div className="hqs-list">
            {sheet === 'info'
              ? <Intel data={data} />
              : <GiftList slices={slices} gifts={priced} colors={colors} total={data.total_ton} regular={data.regular} selected={picked}
                  onSelect={k => { setPicked(k); setSheet(null); scrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' }) }} />}
          </div>
        </div>
      )}
    </div>
  )
}
