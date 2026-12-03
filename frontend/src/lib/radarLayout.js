// Радар моделей: группы по редкости Telegram и раскладка масок по кругу.
// Только расчёты, без вёрстки (вёрстка — collection/ModelRadar.jsx).
// Координаты — в квадрате 390×390 с центром (195, 195); на экране он масштабируется.

export const BOX = 390
const C = BOX / 2
const HUB_R = 46          // центральный круг «BEST»
const RIM = 175           // дальше — подписи секторов
const MIN_ANGLE = 22      // даже сектор из одной модели виден и в него можно попасть пальцем
const SIZES = [40, 36, 33, 30, 28, 26, 24, 22]

// Общая шкала для коллекций, где разных процентов много (Myth Masks, Pet Snakes…):
// одна и та же «0.4–0.5%» во всех коллекциях
const SCALE = [[0.2, 0.3], [0.4, 0.5], [0.6, 0.9], [1, 1.2], [1.3, 2], [2.1, 3], [3.1, 5], [5.1, 100]]
const MAX_EXACT = 6       // столько и меньше процентов — сектор на каждый, без объединения
export const CRAFT_TIERS = ['Legendary', 'Epic', 'Rare', 'Uncommon']

export const isCrafted = r => !!r && !String(r).trim().endsWith('%')
const pct = r => parseFloat(String(r).replace(',', '.'))

// Обычные модели: в центре — самый редкий процент коллекции («лучшие»); вокруг —
// сектор на каждый процент или общая шкала. Без редкости (ещё не пришла) — сектор «?».
// Крафтовые: уровни Telegram, без центра.
export function groupModels(names, rarity, crafted) {
  if (crafted) {
    const groups = CRAFT_TIERS.map(t => ({
      label: t,
      names: names.filter(n => String(rarity[n]).toLowerCase() === t.toLowerCase()).sort(),
    })).filter(g => g.names.length)
    return { hub: [], hubLabel: '', groups }
  }
  const known = names.filter(n => Number.isFinite(pct(rarity[n])))
    .sort((a, b) => pct(rarity[a]) - pct(rarity[b]) || a.localeCompare(b))
  const unknown = names.filter(n => !Number.isFinite(pct(rarity[n]))).sort()
  if (!known.length) return { hub: [], hubLabel: '', groups: unknown.length ? [{ label: '?', names: unknown }] : [] }

  const minV = pct(rarity[known[0]])
  const hub = known.filter(n => pct(rarity[n]) === minV)
  const rest = known.filter(n => pct(rarity[n]) !== minV)
  const values = [...new Set(rest.map(n => pct(rarity[n])))]
  let groups
  if (values.length <= MAX_EXACT) {
    groups = values.map(v => ({ label: `${v}%`, names: rest.filter(n => pct(rarity[n]) === v) }))
  } else {
    groups = SCALE.map(([lo, hi]) => ({
      label: hi >= 100 ? '> 5%' : `${lo}–${hi}%`,
      names: rest.filter(n => pct(rarity[n]) >= lo - 1e-9 && pct(rarity[n]) <= hi + 1e-9),
    })).filter(g => g.names.length)
  }
  if (unknown.length) groups.push({ label: '?', names: unknown })
  return { hub, hubLabel: `${rarity[hub[0]]} · BEST`, groups }
}

// Раскладка: самые крупные маски, при которых все помещаются.
// → { size, points: [{ name, g (номер сектора, -1 = центр), x, y, base }], spans: [[начало°, ширина°]], hubR }
export function layoutRadar({ hub, groups }) {
  const counts = groups.map(g => g.names.length)
  const total = counts.reduce((a, b) => a + b, 0) || 1
  let angles = counts.map(c => Math.max(MIN_ANGLE, 360 * c / total))
  const sum = angles.reduce((a, b) => a + b, 0) || 1
  angles = angles.map(a => a * 360 / sum)

  let points = [], spans = [], size = SIZES[SIZES.length - 1]
  for (const s of SIZES) {
    // кольца равномерно от центрального круга до обода, не теснее размера маски
    const r0 = (hub.length ? HUB_R : 20) + s / 2 + 3, rMax = RIM - s / 2
    const nR = Math.max(1, Math.floor((rMax - r0) / s) + 1)
    const radii = Array.from({ length: nR }, (_, k) => nR === 1 ? r0 : r0 + (rMax - r0) * k / (nR - 1))
    const out = [], sp = []
    let a0 = 0, ok = true
    groups.forEach((g, gi) => {
      const a = angles[gi], pad = 1.5
      let left = g.names.length, j0 = 0
      for (const R of radii) {
        if (!left) break
        const k = Math.floor((a - 2 * pad) * Math.PI / 180 * R / (s + 1)), m = Math.min(k, left)
        for (let j = 0; j < m; j++) {
          const ang = (a0 + pad + (a - 2 * pad) * (j + 0.5) / m) * Math.PI / 180
          out.push({ name: g.names[j0++], g: gi, x: C + R * Math.sin(ang), y: C - R * Math.cos(ang), base: 1 })
        }
        left -= m
      }
      if (left) ok = false
      sp.push([a0, a])
      a0 += a
    })
    points = out; spans = sp; size = s
    if (ok) break
  }

  // центр: лучшие — по кругу, чтобы не налезали друг на друга
  const hubS = Math.min(size * 1.15, hub.length > 4 ? 24 : 32)
  hub.forEach((name, k) => {
    const n = hub.length, r = n <= 2 ? 0 : (hubS + 2) / (2 * Math.sin(Math.PI / n))
    const x = n === 1 ? C : n === 2 ? C + (k - 0.5) * 36 : C + r * Math.sin(2 * Math.PI * k / n)
    const y = n <= 2 ? C - 6 : C - 6 - r * Math.cos(2 * Math.PI * k / n)
    points.push({ name, g: -1, x, y, base: hubS / size })
  })
  return { size, points, spans, hubR: hub.length ? HUB_R : 0 }
}

// Подписи секторов по ободу, повёрнутые по кругу (нижние — головой вверх)
export function rimLabels(groups, spans, R = 183) {
  return groups.map((g, gi) => {
    const m = spans[gi][0] + spans[gi][1] / 2, rad = m * Math.PI / 180
    return { label: g.label, x: C + R * Math.sin(rad), y: C - R * Math.cos(rad), rot: m > 90 && m < 270 ? m + 180 : m }
  })
}

// Ближайшая маска к точке (в координатах BOX); null — промах
export function nearestPoint(points, x, y, size, onlyGroup = null) {
  let best = null, bd = size * 0.8
  for (const p of points) {
    if (onlyGroup !== null && p.g !== onlyGroup) continue
    const d = Math.hypot(p.x - x, p.y - y)
    if (d < bd) { bd = d; best = p }
  }
  return best
}
