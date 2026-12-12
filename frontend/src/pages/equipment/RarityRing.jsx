import { useEffect, useState } from 'react'
import { fetchRarity } from '../../api/listings'
import { groupModels } from '../../lib/radarLayout'

// Круг редкости для Rares (12.12.2026, макет «Rares · выбор редкости по кругу», выбран пользователем).
// Сначала коллекция — потом её модели на круге, как в фильтре моделей Search (lib/radarLayout):
// в центре самый редкий процент, вокруг секторы по возрастанию; вкладка Crafted — уровни.
// Нажатие на сектор (или кнопку под кругом) — считать эти модели редкими. Значение поля —
// список редкостей моделей выбранных секторов («0.1%», «Legendary»…): их и сверяет сервер.
// Так невыполнимую слежку не создать: выбрать можно только то, что в коллекции есть.

const MONO = "'JetBrains Mono', ui-monospace, monospace"
const C = 150, HUB = 44, R1 = 54, R2 = 142, GAP = 0.04

const point = (r, a) => [C + r * Math.sin(a), C - r * Math.cos(a)]

// центр — круг, остальные — куски кольца; ширина сектора — по корню из числа моделей
function geometry(sectors) {
  const ring = sectors.filter(s => !s.hub)
  const weights = ring.map(s => Math.max(Math.sqrt(s.names.length), 1.6))
  const total = weights.reduce((a, b) => a + b, 0) || 1
  let a0 = 0
  return sectors.map(s => {
    if (s.hub) {
      return { ...s, d: `M ${C - HUB} ${C} a ${HUB} ${HUB} 0 1 0 ${2 * HUB} 0 a ${HUB} ${HUB} 0 1 0 ${-2 * HUB} 0 Z`, lx: C, ly: C - 2 }
    }
    const span = (weights[ring.indexOf(s)] / total) * Math.PI * 2
    const s0 = a0 + GAP / 2, e0 = a0 + span - GAP / 2
    a0 += span
    const big = e0 - s0 > Math.PI ? 1 : 0
    const [x1, y1] = point(R2, s0), [x2, y2] = point(R2, e0), [x3, y3] = point(R1, e0), [x4, y4] = point(R1, s0)
    const [lx, ly] = point((R1 + R2) / 2, (s0 + e0) / 2)
    return { ...s, d: `M ${x1} ${y1} A ${R2} ${R2} 0 ${big} 1 ${x2} ${y2} L ${x3} ${y3} A ${R1} ${R1} 0 ${big} 0 ${x4} ${y4} Z`, lx, ly: ly - 2 }
  })
}

export default function RarityRing({ collection, value, onChange, color }) {
  // { модель: «0.1%» | «Legendary» } той коллекции, для которой пришло; другая коллекция — ещё грузится.
  // Сменили коллекцию — ToolConfig пересоздаёт круг (key), вкладка снова «By share»
  const [loaded, setLoaded] = useState({ collection: null, rarity: null })
  const [tab, setTab] = useState('share')

  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchRarity(collection).then(r => {
      if (!alive) return
      const clean = Object.fromEntries(Object.entries(r).filter(([k]) => !k.startsWith('__')))
      setLoaded({ collection, rarity: clean })
      // уже выбранное (Change settings) остаётся, если оно есть в этой коллекции; иначе по
      // умолчанию — самый редкий процент (центр круга)
      const have = new Set(Object.values(clean))
      const kept = value.filter(v => have.has(v))
      const { hub } = groupModels(Object.keys(clean), clean, false)
      onChange(kept.length ? kept : [...new Set(hub.map(n => clean[n]))])
    }).catch(() => alive && setLoaded({ collection, rarity: {} }))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- onChange новый на каждый рендер
  }, [collection])

  if (!collection) {
    return (
      <div className="eq-rr-empty" style={{ '--c': color }}>
        <svg width="84" height="84" viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="56" fill="none" stroke={color} strokeOpacity=".25" strokeDasharray="4 5" />
          <circle cx="60" cy="60" r="34" fill="none" stroke={color} strokeOpacity=".3" strokeDasharray="4 5" />
          <circle cx="60" cy="60" r="14" fill={color} fillOpacity=".15" stroke={color} strokeOpacity=".5" />
        </svg>
        <span>Pick a collection — its models appear on a rarity ring, rarest in the middle.</span>
      </div>
    )
  }
  const rarity = loaded.collection === collection ? loaded.rarity : null
  if (rarity === null) return <div className="eq-rr-empty"><span>Loading the models…</span></div>

  const names = Object.keys(rarity)
  const crafted = tab === 'crafted'
  const { hub, groups } = groupModels(names, rarity, crafted)
  const sectors = geometry([
    ...(hub.length ? [{ hub: true, names: hub, label: rarity[hub[0]] }] : []),
    ...groups.filter(g => g.label !== '?').map(g => ({ names: g.names, label: g.label })),
  ].map(s => ({ ...s, values: [...new Set(s.names.map(n => rarity[n]))] })))
  const picked = s => s.values.every(v => value.includes(v))
  const toggle = s => onChange(picked(s) ? value.filter(v => !s.values.includes(v)) : [...new Set([...value, ...s.values])])
  const count = names.filter(n => value.includes(rarity[n])).length
  const hasCrafted = groupModels(names, rarity, true).groups.length > 0

  return (
    <div className="eq-rr" style={{ '--c': color }}>
      <div className="eq-rr-tabs">
        <button aria-pressed={!crafted} onClick={() => setTab('share')}>By share</button>
        {hasCrafted && <button aria-pressed={crafted} onClick={() => setTab('crafted')}>Crafted</button>}
      </div>
      {sectors.length ? (
        <>
          <svg width="230" height="230" viewBox="0 0 300 300" aria-hidden="true">
            {sectors.map(s => (
              <g key={s.label} onClick={() => toggle(s)} className={picked(s) ? 'on' : ''}>
                <path d={s.d} />
                <text x={s.lx} y={s.ly} className="l">{s.label}</text>
                <text x={s.lx} y={s.ly + 13} className="n">{s.names.length} model{s.names.length === 1 ? '' : 's'}</text>
              </g>
            ))}
          </svg>
          <div className="eq-chips" style={{ justifyContent: 'center' }}>
            {sectors.map(s => (
              <button key={s.label} className="eq-chip" aria-pressed={picked(s)} onClick={() => toggle(s)}
                style={{ font: `700 11.5px ${MONO}`, ...(picked(s) ? { background: `${color}29`, borderColor: `${color}99`, color: '#fff' } : {}) }}>
                {s.label} · {s.names.length}
              </button>
            ))}
          </div>
        </>
      ) : <div className="eq-rr-empty"><span>No rarity data for this collection yet.</span></div>}
      <span className="eq-rr-sum">
        {count ? `${count} model${count === 1 ? ' counts' : 's count'} as rare` : 'Tap a ring to choose'}
      </span>
    </div>
  )
}
