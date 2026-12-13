import { useState, useMemo, useRef, useEffect, useLayoutEffect } from 'react'
import ModelIcon from '../ModelIcon'
import { modelImageUrl } from '../../../../api/listings'
import { BOX, groupModels, layoutRadar, rimLabels, nearestPoint, isCrafted } from '../../../../lib/radarLayout'
import { rarityColor } from '../../../../lib/rarity'
import { rarityChip } from '../cardLook'

// Радар моделей — окно выбора по кнопке Model. Все модели коллекции сразу на одном круге:
// в центре самые редкие (самый редкий процент Telegram), вокруг секторы по процентам Telegram;
// крафтовые — отдельно, переключатель сверху (уровни Legendary / Epic / Rare / Uncommon).
// Нажал на маску — она увеличивается, пока палец на ней (провёл на соседнюю — увеличится
// она); отпустил — выбрал/снял. На мышке наведение только показывает модель в карточке.
// Выбор применяется кнопкой внизу; стрелка «назад» — закрыть без изменений.
// Без размытия фона и теней у каждой маски; луч радара замирает под пальцем.

const PURPLE = '#c4b5fd'
const PRESS_SCALE = 1.9
// Невысокий экран (старые iPhone): карточка модели и подписи компактнее — круг крупнее.
// 07.12.2026 (iPhone 7): карточка ещё на ~30% ниже, кнопки процентов в один ряд с прокруткой
const SHORT_SCREEN = 700
const RADAR_BLEED = 12    // на сколько круг выходит за поля окна с каждой стороны
const ICON_GAP = 1        // маска почти во всю свою ячейку (у картинок и так прозрачные края)

// Цвет уровня крафтовых (Legendary / Epic / Rare / Uncommon) — как в Telegram, тот же, что на
// карточках лотов; у процентов обычных моделей — общий фиолетовый (радужные проценты не нужны)
const tierColor = label => {
  const c = isCrafted(label) && rarityColor(label)
  return c && c.startsWith('#') ? c : PURPLE      // '?' (уровень неизвестен) — фиолетовый
}
// #rrggbb + прозрачность → #rrggbbaa
const tint = (hex, a) => hex + Math.round(a * 255).toString(16).padStart(2, '0')

// Крупная модель в карточке сверху. Чёткие картинки 256 px радар подгружает заранее
// (preloadSharp, как только открылся), так что обычно она сразу чёткая. Не успела — пока
// показываем кусок общей картинки и плавно проявляем чёткую поверх, без рывка.
const BIG = 104, BIG_SHORT = 52
const sharpReady = new Set()       // url чётких картинок, которые браузер уже скачал
const SHADOW = 'drop-shadow(0 6px 14px rgba(0,0,0,0.6))'

function BigModel({ collection, name, icons, size = BIG }) {
  const url = modelImageUrl(collection, name)
  const [loaded, setLoaded] = useState(null)        // url, догрузившийся уже при показе
  const ready = sharpReady.has(url) || loaded === url
  return (
    <div style={{ position: 'relative', width: size, height: size, flexShrink: 0 }}>
      {!sharpReady.has(url) && (
        <ModelIcon name={name} size={size} icons={icons} style={{ filter: SHADOW, opacity: ready ? 0 : 1, transition: 'opacity .2s ease' }} />
      )}
      <img
        key={url}
        src={url}
        alt={name}
        onLoad={() => { sharpReady.add(url); setLoaded(url) }}
        style={{ position: 'absolute', inset: 0, width: size, height: size, objectFit: 'contain', filter: SHADOW,
          opacity: ready ? 1 : 0, transition: sharpReady.has(url) && loaded !== url ? 'none' : 'opacity .2s ease' }}
      />
    </div>
  )
}

// Заранее, в фоне, по 3 за раз — чёткие картинки всех моделей на круге (~14 КБ каждая)
function preloadSharp(urls) {
  let alive = true
  const queue = urls.filter(u => !sharpReady.has(u))
  const next = () => {
    if (!alive || !queue.length) return
    const url = queue.shift()
    const img = new Image()
    img.onload = () => { sharpReady.add(url); next() }
    img.onerror = next
    img.src = url
  }
  for (let i = 0; i < 3; i++) next()
  return () => { alive = false }
}

const fmtTon = v => v == null ? '—' : `${v >= 100 ? Math.round(v) : v.toFixed(2)} TON`
const fmtNum = n => n.toLocaleString('en-US').replace(/,/g, ' ')
const modelsLabel = n => `${n} model${n > 1 ? 's' : ''}`

// текст кнопки внизу: ничего не выбрано — все лоты; выбран и цвет — просто «применить»
// (сколько лотов с цветом, радар не знает); иначе — сколько лотов у выбранных моделей
function ctaText(count, lots, colorActive, pick) {
  if (pick) return count ? `Apply · ${modelsLabel(count)}` : 'All models'   // настройки инструмента: лоты не показываем
  if (!count) return 'Show all lots'
  if (colorActive) return `Apply · ${modelsLabel(count)}`
  return `Show ${fmtNum(lots)} lots · ${modelsLabel(count)}`
}

// подсказка под моделью под пальцем
function hoverHint(selected, available) {
  if (selected) return 'SELECTED · TAP TO REMOVE'
  return available ? 'TAP TO ADD' : ''
}

export default function ModelRadar({ title, models, rarity, selected, icons, colorActive, blacks = [], blackSelected = [], onApply, onClose, pick = false }) {
  const info = useMemo(() => Object.fromEntries(models.map(m => [m.name, m])), [models])
  const allNames = useMemo(() => [...new Set([...Object.keys(rarity), ...models.map(m => m.name)])]
    .filter(n => n && !n.startsWith('__')), [rarity, models])
  const craftNames = useMemo(() => allNames.filter(n => isCrafted(rarity[n])), [allNames, rarity])
  const regNames = useMemo(() => allNames.filter(n => !isCrafted(rarity[n])), [allNames, rarity])
  const hasCraft = craftNames.length > 0 && regNames.length > 0

  const [mode, setMode] = useState(() =>
    craftNames.length && (!regNames.length || (selected.length && selected.every(n => isCrafted(rarity[n])))) ? 'craft' : 'reg')
  const [picked, setPicked] = useState(() => new Set(selected))
  // галочки чёрных фонов справа от выбранных (11.12): Black и Onyx Black — каждая сама по себе.
  // Ни одна не отмечена — фон не фильтруется (все цвета)
  const [blackPick, setBlackPick] = useState(() => new Set(blackSelected))
  const toggleBlack = name => setBlackPick(prev => {
    const next = new Set(prev)
    if (!next.delete(name)) next.add(name)
    return next
  })
  const blackChanged = blackPick.size !== blackSelected.length || blackSelected.some(b => !blackPick.has(b))
  const [focus, setFocus] = useState(null)       // сектор, подсвеченный подписью снизу
  const [hover, setHover] = useState(null)       // модель под пальцем
  const [pressed, setPressed] = useState(null)   // маска под нажатым пальцем — она увеличена

  const crafted = mode === 'craft'
  const grp = useMemo(() => groupModels(crafted ? craftNames : regNames, rarity, crafted), [crafted, craftNames, regNames, rarity])
  const L = useMemo(() => layoutRadar(grp), [grp])
  // чёткие картинки для карточки — заранее: сначала самые редкие (центр), потом остальные
  useEffect(() => preloadSharp(
    [...L.points].sort((p, q) => (p.g === -1 ? -1 : 0) - (q.g === -1 ? -1 : 0)).map(p => modelImageUrl(title, p.name)),
  ), [L, title])
  const labels = useMemo(() => rimLabels(grp.groups, L.spans), [grp, L])
  const hoverPoint = L.points.find(p => p.name === hover) || L.points.find(p => p.g === -1) || L.points[0]
  const available = n => (info[n]?.count || 0) > 0

  // размер круга — сколько помещается между шапкой и низом (на маленьких экранах меньше)
  const areaRef = useRef(null)
  const [box, setBox] = useState(BOX)
  const [short, setShort] = useState(() => window.innerHeight < SHORT_SCREEN)
  useEffect(() => {
    const onResize = () => setShort(window.innerHeight < SHORT_SCREEN)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  const big = short ? BIG_SHORT : BIG
  useLayoutEffect(() => {
    const el = areaRef.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect()
      setBox(Math.max(220, Math.min(r.width - 4, r.height - 4, 440)))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // Escape на десктопе
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const toLocal = e => {
    const r = e.currentTarget.getBoundingClientRect()
    return { x: (e.clientX - r.left) * BOX / r.width, y: (e.clientY - r.top) * BOX / r.height }
  }
  // маски выбираются в любом секторе, даже если подсвечен другой: тогда подсветка
  // снимается совсем, а не переезжает в сектор под пальцем (07.12.2026, раньше переезжала)
  const pointAt = e => { const { x, y } = toLocal(e); return nearestPoint(L.points, x, y, L.size) }
  const onDown = e => {
    e.currentTarget.setPointerCapture?.(e.pointerId)
    const p = pointAt(e)
    if (p && focus !== null && p.g !== focus) setFocus(null)
    setPressed(p ? p.name : '')
    if (p) setHover(p.name)
  }
  const onMove = e => {
    if (pressed === null && e.pointerType !== 'mouse') return
    const p = pointAt(e)
    if (p && p.name !== hover) setHover(p.name)
    if (pressed !== null && (p ? p.name : '') !== pressed) setPressed(p ? p.name : '')
  }
  const onUp = e => {
    const p = pointAt(e)
    if (p && focus !== null && p.g !== focus) setFocus(null)
    if (p && available(p.name)) {
      setPicked(prev => { const s = new Set(prev); if (s.has(p.name)) s.delete(p.name); else s.add(p.name); return s })
      setHover(p.name)
    }
    setPressed(null)
  }
  const switchMode = m => { setMode(m); setFocus(null); setHover(null) }

  // ── подписи групп внизу ──
  const legend = [
    ...(grp.hub.length ? [{ label: String(rarity[grp.hub[0]]), names: grp.hub, g: -1 }] : []),
    ...grp.groups.map((g, gi) => ({ ...g, g: gi })),
  ]

  const pickedList = [...picked]
  const lots = pickedList.reduce((a, n) => a + (info[n]?.count || 0), 0)
  const showBlack = pickedList.length > 0 && blacks.length > 0
  const cta = ctaText(pickedList.length, lots, colorActive || (showBlack && blackPick.size > 0), pick)

  const hv = hoverPoint ? hoverPoint.name : null
  const hvInfo = hv ? info[hv] : null

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 100, display: 'flex', flexDirection: 'column',
      // в настройках инструмента (pick) — плотный фон: под ним шторка с надписями, они просвечивали (13.12)
      background: `radial-gradient(circle at 50% 45%, rgba(88,28,220,0.28), rgba(8,8,8,0.92) 60%), ${pick ? '#080808' : 'rgba(8,8,8,0.88)'}`,
      padding: short
        ? 'calc(var(--tg-top, 0px) + 6px) 16px calc(10px + env(safe-area-inset-bottom))'
        : 'calc(var(--tg-top, 0px) + 10px) 16px calc(16px + env(safe-area-inset-bottom))',
      fontFamily: 'inherit', color: '#fff', animation: 'ow-radar-in 220ms ease',
    }}>
      <style>{`
        @keyframes ow-radar-in { from { opacity: 0; transform: scale(0.97); } to { opacity: 1; transform: none; } }
        @keyframes ow-radar-sweep { to { transform: rotate(360deg); } }
        .ow-radar-dot { transition: transform .14s ease-out, opacity .2s; }
        .ow-legend::-webkit-scrollbar { display: none; }
        @media (prefers-reduced-motion: reduce) {
          .ow-radar-sweep { animation: none !important; }
          .ow-radar-dot { transition: none; }
        }
      `}</style>

      {/* шапка: назад (слева, как на страницах) и Models / Crafted, если есть крафтовые */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexShrink: 0 }}>
        <button onClick={onClose} aria-label="Back" style={{
          width: 32, height: 32, borderRadius: '50%', flexShrink: 0, cursor: 'pointer', padding: 0,
          background: 'rgba(139,92,246,0.12)', border: '1px solid rgba(139,92,246,0.25)',
          color: '#a78bfa', display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
            <polyline points="15 18 9 12 15 6" />
          </svg>
        </button>
        {hasCraft ? (
          <div style={{ flex: 1, display: 'flex', padding: 3, borderRadius: 999, background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)' }}>
            {[['reg', `Models · ${regNames.length}`], ['craft', `Crafted · ${craftNames.length}`]].map(([m, label]) => (
              <button key={m} onClick={() => switchMode(m)} aria-pressed={mode === m} style={{
                flex: 1, padding: short ? '7px 0' : '9px 0', borderRadius: 999, border: 'none', cursor: 'pointer',
                fontSize: 13, fontWeight: 800,
                background: mode === m ? 'linear-gradient(90deg, #7c3aed, #8b5cf6)' : 'transparent',
                color: mode === m ? '#fff' : 'rgba(255,255,255,0.55)',
              }}>{label}</button>
            ))}
          </div>
        ) : (
          <div style={{ flex: 1, fontSize: 17, fontWeight: 800 }}>
            {title} <span style={{ fontSize: 13, fontWeight: 600, color: 'rgba(255,255,255,0.45)' }}>· {allNames.length} models</span>
          </div>
        )}
      </div>

      {/* модель под пальцем — крупно, чтобы рассмотреть (на круге маски мелкие) */}
      <div style={{
        marginTop: short ? 8 : 12, flexShrink: 0, display: 'flex', alignItems: 'center', gap: short ? 10 : 14, padding: short ? '6px 12px' : '12px 14px',
        borderRadius: short ? 16 : 20, background: 'radial-gradient(circle at 18% 50%, rgba(139,92,246,0.28), rgba(23,18,42,0.94) 60%)',
        border: '1px solid rgba(139,92,246,0.35)', minHeight: big + (short ? 12 : 24), boxSizing: 'border-box',
      }}>
        {hv && <BigModel collection={title} name={hv} icons={icons} size={big} />}
        <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: short ? 2 : 6 }}>
          {hv && rarity[hv] && (
            // процент — такая же выпуклая кнопочка, как на карточке лота (07.12.2026), чуть крупнее
            <span style={{ alignSelf: 'flex-start', whiteSpace: 'nowrap', ...rarityChip(rarity[hv]), fontSize: short ? 11 : 13, padding: short ? '1px 6px' : '2px 8px', borderRadius: short ? 6 : 7 }}>
              {rarity[hv]}
            </span>
          )}
          <span style={{ fontSize: short ? 16 : 20, fontWeight: 800, lineHeight: 1.15, overflow: 'hidden', textOverflow: 'ellipsis', display: '-webkit-box', WebkitLineClamp: short ? 1 : 2, WebkitBoxOrient: 'vertical', textTransform: 'capitalize' }}>{hv || '—'}</span>
          <span style={{ fontSize: short ? 12 : 13, color: 'rgba(255,255,255,0.6)' }}>
            {hvInfo?.count ? <>floor <b style={{ color: '#fff' }}>{fmtTon(hvInfo.floor)}</b> · {hvInfo.count} on sale</> : 'not on sale now'}
          </span>
          <span style={{ fontSize: short ? 10 : 11, fontWeight: 800, color: hv && picked.has(hv) ? PURPLE : 'rgba(255,255,255,0.4)' }}>
            {hv ? hoverHint(picked.has(hv), available(hv)) : ''}
          </span>
        </div>
      </div>

      {/* круг */}
      {/* круг шире полей окна (почти от края до края экрана) — маски крупнее */}
      <div ref={areaRef} style={{ flex: 1, minHeight: 0, margin: `0 -${RADAR_BLEED}px`, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ width: box, height: box, position: 'relative' }}>
          <div
            onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp}
            onPointerCancel={() => setPressed(null)}
            style={{
              position: 'absolute', left: 0, top: 0, width: BOX, height: BOX,
              transform: `scale(${box / BOX})`, transformOrigin: '0 0',
              touchAction: 'none', cursor: 'crosshair', WebkitTapHighlightColor: 'transparent', userSelect: 'none',
            }}
          >
            <div style={{ position: 'absolute', inset: 0, borderRadius: '50%', pointerEvents: 'none',
              background: 'radial-gradient(circle, rgba(23,18,42,0) 0 19px, rgba(23,18,42,0.92) 20px 193px, rgba(23,18,42,0) 194px)',
              boxShadow: '0 0 0 1px rgba(139,92,246,0.25), 0 0 60px rgba(124,58,237,0.25)' }} />
            {grp.groups.length > 1 && L.spans.map(([a0], i) => {
              const from = L.hubR ? L.hubR + 2 : 21
              return <div key={i} style={{ position: 'absolute', left: BOX / 2, top: BOX / 2, width: 1.5, height: 193 - from,
                background: 'rgba(167,139,250,0.22)', transformOrigin: '0 0', transform: `rotate(${a0 + 180}deg) translateY(${from}px)`, pointerEvents: 'none' }} />
            })}
            <div className="ow-radar-sweep" style={{ position: 'absolute', inset: 3, borderRadius: '50%', pointerEvents: 'none',
              background: 'conic-gradient(from 0deg, rgba(255,255,255,0.10), rgba(255,255,255,0) 50deg, rgba(255,255,255,0) 360deg)',
              animation: 'ow-radar-sweep 6s linear infinite', animationPlayState: pressed !== null ? 'paused' : 'running' }} />

            {grp.hub.length > 0 && (
              <div style={{ position: 'absolute', left: BOX / 2 - L.hubR, top: BOX / 2 - L.hubR, width: L.hubR * 2, height: L.hubR * 2,
                boxSizing: 'border-box', borderRadius: '50%', pointerEvents: 'none',
                border: '1.5px solid rgba(167,139,250,0.55)',
                // непрозрачный (11.12): здесь самые редкие модели, список под радаром не должен просвечивать
                background: 'radial-gradient(circle, #402c71, #17122a 75%)',
                boxShadow: '0 0 16px rgba(139,92,246,0.35)' }} />
            )}

            {labels.map(l => (
              <span key={l.label} style={{ position: 'absolute', left: l.x, top: l.y, transform: `translate(-50%, -50%) rotate(${l.rot}deg)`,
                fontSize: 10.5, fontWeight: 800, whiteSpace: 'nowrap', pointerEvents: 'none',
                color: crafted ? tierColor(l.label) : 'rgba(196,181,253,0.8)' }}>{l.label}</span>
            ))}

            {L.points.map(p => {
              const on = picked.has(p.name)
              const dim = focus !== null && p.g !== focus
              const big = pressed === p.name
              return (
                <span
                  key={p.name}
                  className="ow-radar-dot"
                  style={{
                    position: 'absolute', left: p.x - L.size / 2, top: p.y - L.size / 2, width: L.size, height: L.size,
                    borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none',
                    transform: `scale(${big ? p.base * PRESS_SCALE : p.base})`, zIndex: big ? 30 : on ? 2 : 1,
                    opacity: dim ? 0.15 : available(p.name) ? 1 : 0.35,
                    background: on ? 'rgba(139,92,246,0.45)' : 'transparent',
                    boxShadow: on ? `0 0 0 1.5px ${PURPLE}, 0 0 12px rgba(139,92,246,0.9)` : 'none',
                  }}
                >
                  <ModelIcon name={p.name} size={L.size - ICON_GAP} icons={icons} />
                </span>
              )
            })}

            {!grp.hub.length && (
              <div style={{ position: 'absolute', left: BOX / 2 - 18, top: BOX / 2 - 18, width: 36, height: 36, borderRadius: '50%',
                background: '#8b5cf6', boxShadow: '0 0 18px rgba(139,92,246,0.9)', display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: 14, fontWeight: 800, pointerEvents: 'none' }}>{picked.size}</div>
            )}
          </div>
        </div>
      </div>

      {/* группы: тап — подсветить только эту */}
      {/* у крафтовых кнопка в цвете своего уровня; числа моделей не пишем (сколько выбрано — в лотке ниже) */}
      <div className="ow-legend" style={{ flexShrink: 0, marginBottom: short ? 6 : 10, ...(short
        ? { overflowX: 'auto', scrollbarWidth: 'none', margin: '0 -16px 6px', padding: '0 16px' }
        : {}) }}>
      <div style={{ display: 'flex', gap: 6, justifyContent: 'center', flexWrap: short ? 'nowrap' : 'wrap', width: short ? 'max-content' : 'auto', margin: '0 auto' }}>
        {legend.map(g => {
          const on = focus === g.g
          const c = crafted ? tierColor(g.label) : null
          return (
            <button key={g.label + g.g} onClick={() => setFocus(on ? null : g.g)} aria-pressed={on} style={{
              padding: short ? '5px 10px' : '6px 11px', borderRadius: 999, cursor: 'pointer', fontSize: short ? 11 : 11.5, fontWeight: 700,
              flexShrink: 0, whiteSpace: 'nowrap',
              color: c || PURPLE,
              background: c ? tint(c, on ? 0.3 : 0.1) : on ? 'rgba(139,92,246,0.3)' : 'rgba(255,255,255,0.05)',
              border: `1px solid ${c ? tint(c, on ? 1 : 0.4) : on ? '#a78bfa' : 'rgba(255,255,255,0.1)'}`,
            }}>{g.label}</button>
          )
        })}
      </div>
      </div>

      {/* выбранные — только когда что-то выбрано */}
      {pickedList.length > 0 && <div style={{ flexShrink: 0, display: 'flex', gap: 8 }}>
      <div style={{ flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: 10, padding: short ? '3px 12px' : '6px 12px', minHeight: short ? 36 : 46, boxSizing: 'border-box',
        borderRadius: 16, background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)' }}>
        <div style={{ flex: 1, minWidth: 0, display: 'flex', overflow: 'hidden' }}>
          {pickedList.slice(0, 12).map(n => (
            <span key={n} style={{ marginRight: -4 }}><ModelIcon name={n} size={short ? 26 : 30} icons={icons} /></span>
          ))}
        </div>
        <span style={{ fontSize: 13, fontWeight: 800, color: PURPLE, whiteSpace: 'nowrap' }}>{pickedList.length} selected</span>
        <button onClick={() => setPicked(new Set())} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.55)', fontSize: 12, fontWeight: 600, padding: '8px 2px', cursor: 'pointer' }}>
          Clear
        </button>
      </div>
      {/* галочки чёрных фонов: одна узкая плашка в стиле соседней, в ней строчка на фон */}
      {showBlack && (
        <div style={{
          flex: 'none', display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '3px 4px',
          minHeight: short ? 36 : 46, boxSizing: 'border-box', borderRadius: 16,
          background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)',
        }}>
          {blacks.map(name => {
            const on = blackPick.has(name)
            return (
              <button key={name} onClick={() => toggleBlack(name)} aria-pressed={on} aria-label={`${name} backdrop`} style={{
                flex: 1, display: 'flex', alignItems: 'center', gap: 7, padding: '0 8px', border: 0, background: 'none',
                cursor: 'pointer', fontFamily: 'inherit', WebkitTapHighlightColor: 'transparent',
              }}>
                <i aria-hidden="true" style={{
                  width: 14, height: 14, flex: 'none', borderRadius: '50%', boxSizing: 'border-box',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', transition: 'background .15s, border-color .15s',
                  border: `1.25px solid ${on ? PURPLE : 'rgba(255,255,255,0.32)'}`, background: on ? PURPLE : 'transparent',
                }}>
                  {on && <svg width="8" height="8" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>}
                </i>
                <span style={{
                  fontSize: 11.5, fontWeight: 600, whiteSpace: 'nowrap', transition: 'color .15s',
                  color: on ? '#fff' : 'rgba(255,255,255,0.55)',
                }}>{name}</span>
              </button>
            )
          })}
        </div>
      )}
      </div>}
      <button onClick={() => onApply(pickedList, showBlack && blackChanged ? blacks.filter(b => blackPick.has(b)) : undefined)} style={{
        flexShrink: 0, marginTop: short ? 6 : 10, width: '100%', padding: short ? 11 : 15, borderRadius: 16, border: 'none', cursor: 'pointer',
        background: 'linear-gradient(90deg, #7c3aed, #8b5cf6)', color: '#fff', fontSize: 15, fontWeight: 800,
        boxShadow: '0 8px 24px rgba(124,58,237,0.45)',
      }}>{cta}</button>
    </div>
  )
}
