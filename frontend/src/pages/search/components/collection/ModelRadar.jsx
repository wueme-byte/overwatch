import { useState, useMemo, useEffect } from 'react'
import { modelImageUrl } from '../../../../api/listings'
import { groupModels, layoutRadar, rimLabels, isCrafted } from '../../../../lib/radarLayout'
import RadarDial from './radar/RadarDial'
import RadarModelCard from './radar/RadarModelCard'
import { BlackChecks, PickedTray, RadarLegend } from './radar/RadarTray'
import { preloadSharp } from './radar/sharpImages'
import { useRadarPress } from './radar/useRadarPress'
import { useRadarSize } from './radar/useRadarSize'
import useBackButton from '../../../../hooks/useBackButton'
import { SHEET } from '../../../../lib/backStack'

// Радар моделей — окно выбора по кнопке Model. Все модели коллекции сразу на одном круге:
// в центре самые редкие (самый редкий процент Telegram), вокруг секторы по процентам Telegram;
// крафтовые — отдельно, переключатель сверху (уровни Legendary / Epic / Rare / Uncommon).
// Нажал на маску — она увеличивается, пока палец на ней (провёл на соседнюю — увеличится
// она); отпустил — выбрал/снял. На мышке наведение только показывает модель в карточке.
// Выбор применяется кнопкой внизу; стрелка «назад» — закрыть без изменений.
// Без размытия фона и теней у каждой маски; луч радара замирает под пальцем.

const RADAR_BLEED = 12    // на сколько круг выходит за поля окна с каждой стороны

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

// выбрать / снять одно имя в наборе
const flip = name => prev => {
  const next = new Set(prev)
  if (!next.delete(name)) next.add(name)
  return next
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
  const toggleBlack = name => setBlackPick(flip(name))
  const blackChanged = blackPick.size !== blackSelected.length || blackSelected.some(b => !blackPick.has(b))

  const crafted = mode === 'craft'
  const grp = useMemo(() => groupModels(crafted ? craftNames : regNames, rarity, crafted), [crafted, craftNames, regNames, rarity])
  const L = useMemo(() => layoutRadar(grp), [grp])
  // чёткие картинки для карточки — заранее: сначала самые редкие (центр), потом остальные
  useEffect(() => preloadSharp(
    [...L.points].sort((p, q) => (p.g === -1 ? -1 : 0) - (q.g === -1 ? -1 : 0)).map(p => modelImageUrl(title, p.name)),
  ), [L, title])
  const labels = useMemo(() => rimLabels(grp.groups, L.spans), [grp, L])
  const available = n => (info[n]?.count || 0) > 0
  const press = useRadarPress(L, available, name => setPicked(flip(name)))
  const hoverPoint = L.points.find(p => p.name === press.hover) || L.points.find(p => p.g === -1) || L.points[0]
  const { areaRef, box, short } = useRadarSize()

  // Escape на десктопе
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  useBackButton(onClose, SHEET)

  const switchMode = m => { setMode(m); press.reset() }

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

      <RadarModelCard collection={title} name={hv} info={hvInfo} rarity={rarity} icons={icons}
        picked={picked} available={available} short={short} />

      {/* круг */}
      {/* круг шире полей окна (почти от края до края экрана) — маски крупнее */}
      <div ref={areaRef} style={{ flex: 1, minHeight: 0, margin: `0 -${RADAR_BLEED}px`, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ width: box, height: box, position: 'relative' }}>
          <RadarDial box={box} L={L} grp={grp} labels={labels} crafted={crafted} icons={icons}
            picked={picked} available={available} press={press} />
        </div>
      </div>

      <RadarLegend legend={legend} focus={press.focus} setFocus={press.setFocus} crafted={crafted} short={short} />

      {/* выбранные — только когда что-то выбрано */}
      {pickedList.length > 0 && (
        <PickedTray names={pickedList} icons={icons} onClear={() => setPicked(new Set())} short={short}>
          {showBlack && <BlackChecks blacks={blacks} picked={blackPick} toggle={toggleBlack} short={short} />}
        </PickedTray>
      )}
      <button onClick={() => onApply(pickedList, showBlack && blackChanged ? blacks.filter(b => blackPick.has(b)) : undefined)} style={{
        flexShrink: 0, marginTop: short ? 6 : 10, width: '100%', padding: short ? 11 : 15, borderRadius: 16, border: 'none', cursor: 'pointer',
        background: 'linear-gradient(90deg, #7c3aed, #8b5cf6)', color: '#fff', fontSize: 15, fontWeight: 800,
        boxShadow: '0 8px 24px rgba(124,58,237,0.45)',
      }}>{cta}</button>
    </div>
  )
}
