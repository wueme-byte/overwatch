import { useState, useMemo, useRef, useEffect, useLayoutEffect } from 'react'
import ModelIcon from '../ModelIcon'
import { BOX, groupModels, layoutRadar, rimLabels, nearestPoint, isCrafted } from '../../../../lib/radarLayout'

// Радар моделей — окно выбора по кнопке Model. Все модели коллекции сразу на одном круге:
// в центре «BEST» (самый редкий процент Telegram), вокруг секторы по процентам Telegram;
// крафтовые — отдельно, переключатель сверху (уровни Legendary / Epic / Rare / Uncommon).
// Ведёшь пальцем — маски под ним увеличиваются (лупа), отпустил на маске — выбрал/снял.
// Выбор применяется кнопкой внизу; закрыть крестиком — без изменений.
//
// Быстродействие: лупа меняет стили масок напрямую (без перерисовки React), не чаще
// раза за кадр; без размытия фона и теней у каждой маски; луч радара замирает под пальцем.

const PURPLE = '#c4b5fd'
const LENS_R = 70

const fmtTon = v => v == null ? '—' : `${v >= 100 ? Math.round(v) : v.toFixed(2)} TON`
const fmtNum = n => n.toLocaleString('en-US').replace(/,/g, ' ')

export default function ModelRadar({ title, models, rarity, selected, icons, colorActive, onApply, onClose }) {
  const info = useMemo(() => Object.fromEntries(models.map(m => [m.name, m])), [models])
  const allNames = useMemo(() => [...new Set([...Object.keys(rarity), ...models.map(m => m.name)])]
    .filter(n => n && !n.startsWith('__')), [rarity, models])
  const craftNames = useMemo(() => allNames.filter(n => isCrafted(rarity[n])), [allNames, rarity])
  const regNames = useMemo(() => allNames.filter(n => !isCrafted(rarity[n])), [allNames, rarity])
  const hasCraft = craftNames.length > 0 && regNames.length > 0

  const [mode, setMode] = useState(() =>
    craftNames.length && (!regNames.length || (selected.length && selected.every(n => isCrafted(rarity[n])))) ? 'craft' : 'reg')
  const [picked, setPicked] = useState(() => new Set(selected))
  const [focus, setFocus] = useState(null)       // сектор, подсвеченный подписью снизу
  const [hover, setHover] = useState(null)       // модель под пальцем
  const [touching, setTouching] = useState(false)

  const crafted = mode === 'craft'
  const grp = useMemo(() => groupModels(crafted ? craftNames : regNames, rarity, crafted), [crafted, craftNames, regNames, rarity])
  const L = useMemo(() => layoutRadar(grp), [grp])
  const labels = useMemo(() => rimLabels(grp.groups, L.spans), [grp, L])
  const hoverPoint = L.points.find(p => p.name === hover) || L.points.find(p => p.g === -1) || L.points[0]
  const hg = hoverPoint ? hoverPoint.g : null
  const available = n => (info[n]?.count || 0) > 0

  // размер круга — сколько помещается между шапкой и низом (на маленьких экранах меньше)
  const areaRef = useRef(null)
  const [box, setBox] = useState(BOX)
  useLayoutEffect(() => {
    const el = areaRef.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect()
      setBox(Math.max(220, Math.min(r.width - 8, r.height - 8, 440)))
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

  // ── лупа: напрямую в стили, раз за кадр ──
  const dotRefs = useRef(new Map())
  const frame = useRef(0)
  const applyLens = (x, y) => {
    for (const p of L.points) {
      const el = dotRefs.current.get(p.name)
      if (!el) continue
      let s = p.base
      if (x !== null) {
        const d = Math.hypot(p.x - x, p.y - y)
        if (d < LENS_R) s *= 1 + (1 - d / LENS_R) ** 2
      }
      el.style.transform = `scale(${s.toFixed(3)})`
      el.style.zIndex = String(Math.round(s * 10))
    }
  }
  const lensAt = (x, y) => {
    cancelAnimationFrame(frame.current)
    frame.current = requestAnimationFrame(() => applyLens(x, y))
  }
  useEffect(() => () => cancelAnimationFrame(frame.current), [])

  const toLocal = e => {
    const r = e.currentTarget.getBoundingClientRect()
    return { x: (e.clientX - r.left) * BOX / r.width, y: (e.clientY - r.top) * BOX / r.height }
  }
  const track = e => {
    const { x, y } = toLocal(e)
    lensAt(x, y)
    const p = nearestPoint(L.points, x, y, L.size, focus)
    if (p && p.name !== hover) setHover(p.name)
  }
  const onDown = e => {
    e.currentTarget.setPointerCapture?.(e.pointerId)
    setTouching(true)
    track(e)
  }
  const onMove = e => { if (touching || e.pointerType === 'mouse') track(e) }
  const onUp = e => {
    const { x, y } = toLocal(e)
    const p = nearestPoint(L.points, x, y, L.size, focus)
    if (p && available(p.name)) {
      setPicked(prev => { const s = new Set(prev); if (s.has(p.name)) s.delete(p.name); else s.add(p.name); return s })
      setHover(p.name)
    }
    setTouching(false)
    if (e.pointerType !== 'mouse') lensAt(null, null)
  }
  const onLeave = e => { if (e.pointerType === 'mouse') lensAt(null, null) }
  const switchMode = m => { setMode(m); setFocus(null); setHover(null) }

  // ── подписи групп внизу ──
  const legend = [
    ...(grp.hub.length ? [{ label: String(rarity[grp.hub[0]]), names: grp.hub, g: -1 }] : []),
    ...grp.groups.map((g, gi) => ({ ...g, g: gi })),
  ]

  const pickedList = [...picked]
  const lots = pickedList.reduce((a, n) => a + (info[n]?.count || 0), 0)
  const cta = !pickedList.length ? 'Show all lots'
    : colorActive ? `Apply · ${pickedList.length} model${pickedList.length > 1 ? 's' : ''}`
      : `Show ${fmtNum(lots)} lots · ${pickedList.length} model${pickedList.length > 1 ? 's' : ''}`

  const hv = hoverPoint ? hoverPoint.name : null
  const hvInfo = hv ? info[hv] : null
  const wedge = hg !== null && hg >= 0
    ? `conic-gradient(from ${L.spans[hg][0]}deg, rgba(139,92,246,0.42) 0deg, rgba(124,58,237,0.22) ${L.spans[hg][1]}deg, transparent ${L.spans[hg][1]}deg)`
    : 'none'

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 100, display: 'flex', flexDirection: 'column',
      background: 'radial-gradient(circle at 50% 45%, rgba(88,28,220,0.28), rgba(8,8,8,0.92) 60%), rgba(8,8,8,0.88)',
      padding: 'calc(var(--tg-top, 0px) + 10px) 16px calc(16px + env(safe-area-inset-bottom))',
      fontFamily: 'inherit', color: '#fff', animation: 'ow-radar-in 220ms ease',
    }}>
      <style>{`
        @keyframes ow-radar-in { from { opacity: 0; transform: scale(0.97); } to { opacity: 1; transform: none; } }
        @keyframes ow-radar-sweep { to { transform: rotate(360deg); } }
        .ow-radar-dot { transition: transform .12s ease-out, opacity .2s; }
        @media (prefers-reduced-motion: reduce) {
          .ow-radar-sweep { animation: none !important; }
          .ow-radar-dot { transition: none; }
        }
      `}</style>

      {/* шапка: Models / Crafted (если есть крафтовые) и крестик */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0 }}>
        {hasCraft ? (
          <div style={{ flex: 1, display: 'flex', padding: 3, borderRadius: 999, background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)' }}>
            {[['reg', `Models · ${regNames.length}`], ['craft', `Crafted · ${craftNames.length}`]].map(([m, label]) => (
              <button key={m} onClick={() => switchMode(m)} aria-pressed={mode === m} style={{
                flex: 1, padding: '9px 0', borderRadius: 999, border: 'none', cursor: 'pointer',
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
        <button onClick={onClose} aria-label="Close" style={{
          width: 40, height: 40, borderRadius: '50%', flexShrink: 0, cursor: 'pointer',
          background: 'rgba(255,255,255,0.08)', border: '1px solid rgba(255,255,255,0.12)',
          color: 'rgba(255,255,255,0.75)', display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
            <line x1="6" y1="6" x2="18" y2="18" /><line x1="18" y1="6" x2="6" y2="18" />
          </svg>
        </button>
      </div>

      {/* модель под пальцем */}
      <div style={{
        marginTop: 10, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 12, padding: '8px 12px',
        borderRadius: 18, background: 'rgba(23,18,42,0.92)', border: '1px solid rgba(139,92,246,0.35)', minHeight: 52,
      }}>
        {hv && <ModelIcon name={hv} size={52} icons={icons} />}
        <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
            {hv && rarity[hv] && (
              <span style={{ padding: '2px 7px', borderRadius: 6, background: 'rgba(139,92,246,0.25)', color: PURPLE, fontSize: 10, fontWeight: 800, whiteSpace: 'nowrap' }}>
                {isCrafted(rarity[hv]) ? String(rarity[hv]).toUpperCase() : rarity[hv]}
              </span>
            )}
            <span style={{ fontSize: 15, fontWeight: 800, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', textTransform: 'capitalize' }}>{hv || '—'}</span>
          </div>
          <span style={{ fontSize: 12, color: 'rgba(255,255,255,0.6)' }}>
            {hvInfo?.count ? <>floor <b style={{ color: '#fff' }}>{fmtTon(hvInfo.floor)}</b> · {hvInfo.count} on sale</> : 'not on sale now'}
          </span>
        </div>
        <span style={{ fontSize: 10, fontWeight: 800, textAlign: 'right', width: 56, color: hv && picked.has(hv) ? PURPLE : 'rgba(255,255,255,0.4)' }}>
          {hv && picked.has(hv) ? 'SELECTED' : hv && available(hv) ? 'TAP TO ADD' : ''}
        </span>
      </div>

      {/* круг */}
      <div ref={areaRef} style={{ flex: 1, minHeight: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ width: box, height: box, position: 'relative' }}>
          <div
            onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerLeave={onLeave}
            onPointerCancel={() => { setTouching(false); lensAt(null, null) }}
            style={{
              position: 'absolute', left: 0, top: 0, width: BOX, height: BOX,
              transform: `scale(${box / BOX})`, transformOrigin: '0 0',
              touchAction: 'none', cursor: 'crosshair', WebkitTapHighlightColor: 'transparent', userSelect: 'none',
            }}
          >
            <div style={{ position: 'absolute', inset: 0, borderRadius: '50%', pointerEvents: 'none',
              background: 'radial-gradient(circle, rgba(23,18,42,0) 0 19px, rgba(23,18,42,0.92) 20px 193px, rgba(23,18,42,0) 194px)',
              boxShadow: '0 0 0 1px rgba(139,92,246,0.25), 0 0 60px rgba(124,58,237,0.25)' }} />
            <div style={{ position: 'absolute', inset: 0, borderRadius: '50%', pointerEvents: 'none', background: wedge,
              WebkitMaskImage: 'radial-gradient(circle, transparent 20px, #000 21px, #000 193px, transparent 194px)',
              maskImage: 'radial-gradient(circle, transparent 20px, #000 21px, #000 193px, transparent 194px)' }} />
            {grp.groups.length > 1 && L.spans.map(([a0], i) => {
              const from = L.hubR ? L.hubR + 2 : 21
              return <div key={i} style={{ position: 'absolute', left: BOX / 2, top: BOX / 2, width: 1.5, height: 193 - from,
                background: 'rgba(167,139,250,0.22)', transformOrigin: '0 0', transform: `rotate(${a0 + 180}deg) translateY(${from}px)`, pointerEvents: 'none' }} />
            })}
            <div className="ow-radar-sweep" style={{ position: 'absolute', inset: 3, borderRadius: '50%', pointerEvents: 'none',
              background: 'conic-gradient(from 0deg, rgba(255,255,255,0.10), rgba(255,255,255,0) 50deg, rgba(255,255,255,0) 360deg)',
              animation: 'ow-radar-sweep 6s linear infinite', animationPlayState: touching ? 'paused' : 'running' }} />

            {grp.hub.length > 0 && (
              <>
                <div style={{ position: 'absolute', left: BOX / 2 - L.hubR, top: BOX / 2 - L.hubR, width: L.hubR * 2, height: L.hubR * 2,
                  boxSizing: 'border-box', borderRadius: '50%', pointerEvents: 'none',
                  border: `1.5px solid ${hg === -1 ? PURPLE : 'rgba(167,139,250,0.55)'}`,
                  background: 'radial-gradient(circle, rgba(139,92,246,0.35), rgba(23,18,42,0.95) 75%)',
                  boxShadow: hg === -1 ? '0 0 28px rgba(139,92,246,0.85)' : '0 0 16px rgba(139,92,246,0.35)' }} />
                <span style={{ position: 'absolute', left: BOX / 2, top: BOX / 2 + L.hubR - 14, transform: 'translate(-50%, -50%)', zIndex: 41,
                  padding: '1px 7px', borderRadius: 999, background: '#8b5cf6', fontSize: 9.5, fontWeight: 800, whiteSpace: 'nowrap', pointerEvents: 'none' }}>
                  {grp.hubLabel}
                </span>
              </>
            )}

            {labels.map((l, i) => (
              <span key={l.label} style={{ position: 'absolute', left: l.x, top: l.y, transform: `translate(-50%, -50%) rotate(${l.rot}deg)`,
                fontSize: 10.5, fontWeight: 800, whiteSpace: 'nowrap', pointerEvents: 'none',
                color: i === hg ? '#fff' : 'rgba(196,181,253,0.75)' }}>{l.label}</span>
            ))}

            {L.points.map(p => {
              const on = picked.has(p.name)
              const dim = focus !== null && p.g !== focus
              return (
                <span
                  key={p.name}
                  ref={el => { if (el) dotRefs.current.set(p.name, el); else dotRefs.current.delete(p.name) }}
                  className="ow-radar-dot"
                  style={{
                    position: 'absolute', left: p.x - L.size / 2, top: p.y - L.size / 2, width: L.size, height: L.size,
                    borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none',
                    transform: `scale(${p.base})`,
                    opacity: dim ? 0.15 : available(p.name) ? 1 : 0.35,
                    background: on ? 'rgba(139,92,246,0.45)' : 'transparent',
                    boxShadow: on ? `0 0 0 1.5px ${PURPLE}, 0 0 12px rgba(139,92,246,0.9)` : 'none',
                  }}
                >
                  <ModelIcon name={p.name} size={L.size - 4} icons={icons} />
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
      <div style={{ flexShrink: 0, display: 'flex', gap: 6, justifyContent: 'center', flexWrap: 'wrap', marginBottom: 10 }}>
        {legend.map(g => {
          const on = focus === g.g, n = g.names.filter(x => picked.has(x)).length
          return (
            <button key={g.label + g.g} onClick={() => setFocus(on ? null : g.g)} aria-pressed={on} style={{
              display: 'flex', alignItems: 'center', gap: 6, padding: '6px 10px', borderRadius: 999, cursor: 'pointer',
              background: on ? 'rgba(139,92,246,0.3)' : 'rgba(255,255,255,0.05)',
              border: `1px solid ${on ? '#a78bfa' : 'rgba(255,255,255,0.1)'}`, color: '#fff', fontSize: 11.5, fontWeight: 700,
            }}>
              <span style={{ color: PURPLE }}>{g.label}</span>
              <span style={{ color: 'rgba(255,255,255,0.45)' }}>{n ? `${n}/${g.names.length}` : g.names.length}</span>
            </button>
          )
        })}
      </div>

      {/* выбранные и кнопка */}
      <div style={{ flexShrink: 0, display: 'flex', alignItems: 'center', gap: 10, padding: '6px 12px', minHeight: 46, boxSizing: 'border-box',
        borderRadius: 16, background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)' }}>
        <div style={{ flex: 1, minWidth: 0, display: 'flex', overflow: 'hidden' }}>
          {pickedList.slice(0, 12).map(n => (
            <span key={n} style={{ marginRight: -4 }}><ModelIcon name={n} size={30} icons={icons} /></span>
          ))}
        </div>
        <span style={{ fontSize: 13, fontWeight: 800, color: PURPLE, whiteSpace: 'nowrap' }}>{pickedList.length} selected</span>
        <button onClick={() => setPicked(new Set())} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.55)', fontSize: 12, fontWeight: 600, padding: '8px 2px', cursor: 'pointer' }}>
          Clear
        </button>
      </div>
      <button onClick={() => onApply(pickedList)} style={{
        flexShrink: 0, marginTop: 10, width: '100%', padding: 15, borderRadius: 16, border: 'none', cursor: 'pointer',
        background: 'linear-gradient(90deg, #7c3aed, #8b5cf6)', color: '#fff', fontSize: 15, fontWeight: 800,
        boxShadow: '0 8px 24px rgba(124,58,237,0.45)',
      }}>{cta}</button>
    </div>
  )
}
