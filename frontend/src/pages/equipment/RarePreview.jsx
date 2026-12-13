import { useEffect, useState } from 'react'
import { fetchRarity } from '../../api/listings'

// Что поймает Rares в выбранной коллекции (12.12.2026, решение пользователя): две самые редкие
// категории по проценту Telegram — их находит сервер сам (watch_match.LotIndex.rarest), здесь
// только показываем. Круг: в центре самая редкая категория, рядом вторая, остальные модели —
// одним тусклым сектором. Значение поля — true, когда есть что ловить (Deploy доступен).

const C = 150, HUB = 44, R1 = 54, R2 = 142, GAP = 0.05
const point = (r, a) => [C + r * Math.sin(a), C - r * Math.cos(a)]
const pct = s => (String(s).trim().endsWith('%') ? parseFloat(String(s).replace(',', '.')) : NaN)

function arc(a0, a1) {
  const s = a0 + GAP / 2, e = a1 - GAP / 2, big = e - s > Math.PI ? 1 : 0
  const [x1, y1] = point(R2, s), [x2, y2] = point(R2, e), [x3, y3] = point(R1, e), [x4, y4] = point(R1, s)
  const [lx, ly] = point((R1 + R2) / 2, (s + e) / 2)
  return { d: `M ${x1} ${y1} A ${R2} ${R2} 0 ${big} 1 ${x2} ${y2} L ${x3} ${y3} A ${R1} ${R1} 0 ${big} 0 ${x4} ${y4} Z`, lx, ly: ly - 2 }
}

// две самые редкие категории и все остальные модели — с процентами по точному значению
function rareTiers(rarity) {
  // 13.12: «редкие» — только 1 % и реже, как на сервере (watch_match.RARE_MAX_PCT)
  const values = [...new Set(Object.values(rarity).map(pct).filter(v => Number.isFinite(v) && v <= 1))].sort((a, b) => a - b)
  const names = v => Object.keys(rarity).filter(n => pct(rarity[n]) === v)
  const [first, second] = values
  return {
    first: first === undefined ? null : { label: `${first}%`, names: names(first) },
    second: second === undefined ? null : { label: `${second}%`, names: names(second) },
    rest: Object.keys(rarity).filter(n => !Number.isFinite(pct(rarity[n])) || (pct(rarity[n]) !== first && pct(rarity[n]) !== second)).length,
  }
}

export default function RarePreview({ collection, onChange, color }) {
  const [loaded, setLoaded] = useState({ collection: null, rarity: null, failed: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchRarity(collection).then(r => {
      if (!alive) return
      const clean = Object.fromEntries(Object.entries(r).filter(([k]) => !k.startsWith('__')))
      setLoaded({ collection, rarity: clean, failed: false })
      onChange(!!rareTiers(clean).first)
    }).catch(() => {
      if (!alive) return
      setLoaded({ collection, rarity: null, failed: true })
      onChange(false)
    })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- onChange новый на каждый рендер
  }, [collection, attempt])

  if (!collection) {
    return (
      <div className="eq-rr-empty" style={{ '--c': color }}>
        <svg width="84" height="84" viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="56" fill="none" stroke={color} strokeOpacity=".25" strokeDasharray="4 5" />
          <circle cx="60" cy="60" r="34" fill="none" stroke={color} strokeOpacity=".3" strokeDasharray="4 5" />
          <circle cx="60" cy="60" r="14" fill={color} fillOpacity=".15" stroke={color} strokeOpacity=".5" />
        </svg>
        <span>Pick a collection — we find its two rarest tiers for you.</span>
      </div>
    )
  }
  const mine = loaded.collection === collection
  if (mine && loaded.failed) {
    return (
      <div className="eq-rr-empty" style={{ '--c': color }}>
        <span>Couldn’t load this collection’s models.</span>
        <button className="eq-chip" onClick={() => { onChange(false); setAttempt(a => a + 1) }}>Try again</button>
      </div>
    )
  }
  if (!mine) return <div className="eq-rr-empty" style={{ '--c': color }}><span>Loading the models…</span></div>

  const { first, second, rest } = rareTiers(loaded.rarity)
  if (!first) return <div className="eq-rr-empty" style={{ '--c': color }}><span>No models rarer than 1% in this collection.</span></div>

  const total = (second?.names.length || 0) + rest || 1
  const secondSpan = second ? Math.max((second.names.length / total) * Math.PI * 2, 0.9) : 0
  const sectors = [
    second && { ...arc(0, secondSpan), on: true, label: second.label, n: second.names.length },
    rest > 0 && { ...arc(secondSpan, Math.PI * 2), on: false, label: 'the rest', n: rest },
  ].filter(Boolean)
  const caught = first.names.length + (second?.names.length || 0)
  const many = n => `${n} model${n === 1 ? '' : 's'}`

  return (
    <div className="eq-rr" style={{ '--c': color }}>
      <svg width="210" height="210" viewBox="0 0 300 300" role="img"
        aria-label={`Rarest tiers: ${first.label}${second ? ` and ${second.label}` : ''}`}>
        {sectors.map(s => (
          <g key={s.label} className={s.on ? 'on' : ''}>
            <path d={s.d} />
            <text x={s.lx} y={s.ly} className="l">{s.label}</text>
            <text x={s.lx} y={s.ly + 13} className="n">{many(s.n)}</text>
          </g>
        ))}
        <g className="on">
          <path d={`M ${C - HUB} ${C} a ${HUB} ${HUB} 0 1 0 ${2 * HUB} 0 a ${HUB} ${HUB} 0 1 0 ${-2 * HUB} 0 Z`} />
          <text x={C} y={C - 2} className="l">{first.label}</text>
          <text x={C} y={C + 11} className="n">{many(first.names.length)}</text>
        </g>
      </svg>
      <span className="eq-rr-sum">
        Watching the {second ? 'two rarest tiers' : 'rarest tier'}: <b>{first.label}{second ? ` · ${second.label}` : ''}</b> — {many(caught)}
      </span>
    </div>
  )
}
