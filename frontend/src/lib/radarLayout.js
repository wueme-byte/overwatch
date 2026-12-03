// Радар моделей: группы по редкости Telegram и раскладка масок по кругу.
// Только расчёты, без вёрстки (вёрстка — collection/ModelRadar.jsx).
// Координаты — в квадрате 390×390 с центром (195, 195); на экране он масштабируется.

export const BOX = 390
const C = BOX / 2
const HUB_MIN_R = 40      // центральный круг — самые редкие (растёт, если их много)
const HUB_GAP = 4         // зазор между центральным кругом и секторами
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

// Обычные модели: в центре — самый редкий процент коллекции (лучшие); вокруг —
// сектор на каждый процент или общая шкала. Без редкости (ещё не пришла) — сектор «?».
// Крафтовые: уровни Telegram, без центра.
export function groupModels(names, rarity, crafted) {
  if (crafted) {
    const groups = CRAFT_TIERS.map(t => ({
      label: t,
      names: names.filter(n => String(rarity[n]).toLowerCase() === t.toLowerCase()).sort(),
    })).filter(g => g.names.length)
    return { hub: [], groups }
  }
  const known = names.filter(n => Number.isFinite(pct(rarity[n])))
    .sort((a, b) => pct(rarity[a]) - pct(rarity[b]) || a.localeCompare(b))
  const unknown = names.filter(n => !Number.isFinite(pct(rarity[n]))).sort()
  if (!known.length) return { hub: [], groups: unknown.length ? [{ label: '?', names: unknown }] : [] }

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
  return { hub, groups }
}

// Раскладка: самые крупные маски, при которых все помещаются.
// Центр растёт под число самых редких моделей (у Plush Pepes 1% — у 14 моделей,
// у Jelly Bunnies 0.5% — у 50): они кольцами внутри круга, секторы — снаружи.
// → { size, points: [{ name, g (номер сектора, -1 = центр), x, y, base }], spans: [[начало°, ширина°]], hubR }
export function layoutRadar({ hub, groups }) {
  const counts = groups.map(g => g.names.length)
  const total = counts.reduce((a, b) => a + b, 0) || 1
  const startAngles = normalize(counts.map(c => Math.max(MIN_ANGLE, 360 * c / total)))

  let best = null
  for (const s of SIZES) {
    const center = hubPoints(hub, s)
    const r0 = (hub.length ? center.r + HUB_GAP : 20) + s / 2 + 3, rMax = RIM - s / 2
    if (r0 > rMax + 0.1) continue
    const nR = Math.max(1, Math.floor((rMax - r0) / s) + 1)
    const radii = Array.from({ length: nR }, (_, k) => nR === 1 ? r0 : r0 + (rMax - r0) * k / (nR - 1))
    const fits = (n, a) => radii.reduce((sum, R) => sum + Math.floor((a - 3) * Math.PI / 180 * R / (s + 1)), 0) >= n
    // узкому сектору тесно (во внутренних кольцах в него не влезает ни одна маска) —
    // он забирает угол у сектора, где места с запасом
    let angles = [...startAngles], ok = false
    for (let step = 0; step < 60; step++) {
      const tight = counts.findIndex((n, gi) => !fits(n, angles[gi]))
      if (tight < 0) { ok = true; break }
      const donor = angles.map((a, gi) => [gi, a - minAngleFor(counts[gi], radii, s)]).sort((x, y) => y[1] - x[1])[0]
      if (!donor || donor[0] === tight || donor[1] <= 1) break
      const d = Math.min(3, donor[1] / 2)
      angles[tight] += d
      angles[donor[0]] -= d
    }
    const out = [...center.points], spans = []
    let a0 = 0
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
      spans.push([a0, a])
      a0 += a
    })
    best = { size: s, points: out, spans, hubR: hub.length ? center.r : 0 }
    if (ok) break
  }
  return best
}

const normalize = arr => { const sum = arr.reduce((a, b) => a + b, 0) || 1; return arr.map(a => a * 360 / sum) }

// сколько угла нужно сектору из n масок при этих кольцах
function minAngleFor(n, radii, s) {
  for (let a = MIN_ANGLE; a <= 360; a += 1) {
    if (radii.reduce((sum, R) => sum + Math.floor((a - 3) * Math.PI / 180 * R / (s + 1)), 0) >= n) return a
  }
  return 360
}

// Самые редкие — в центральном круге. 1–2 модели чуть крупнее, в ряд; 3–6 — по кругу;
// больше — сплошными кольцами от середины (1, 6, 12, 18… мест).
// → { points, r — радиус круга }
function hubPoints(hub, s) {
  const n = hub.length
  if (!n) return { points: [], r: 0 }
  const cy = C
  const pt = (name, x, y, base = 1) => ({ name, g: -1, x, y, base })
  let points = []
  if (n <= 2) {
    const big = Math.min(s * 1.15, 32), base = big / s
    points = hub.map((name, k) => pt(name, n === 1 ? C : C + (k - 0.5) * (big + 4), cy, base))
  } else if (n <= 6) {
    const rr = (s + 2) / (2 * Math.sin(Math.PI / n))
    points = hub.map((name, k) => pt(name, C + rr * Math.sin(2 * Math.PI * k / n), cy - rr * Math.cos(2 * Math.PI * k / n)))
  } else {
    let i = 0, ring = 0
    while (i < n) {
      const rr = ring * (s + 1)
      const cap = ring === 0 ? 1 : Math.floor(2 * Math.PI * rr / (s + 1))
      const m = Math.min(cap, n - i)
      for (let j = 0; j < m; j++) {
        const ang = 2 * Math.PI * (j + (ring % 2) * 0.5) / m
        points.push(pt(hub[i++], C + rr * Math.sin(ang), cy - rr * Math.cos(ang)))
      }
      ring++
    }
  }
  const half = p => s * p.base / 2
  const r = Math.max(HUB_MIN_R, ...points.map(p => Math.hypot(p.x - C, p.y - C) + half(p) + 4))
  return { points, r }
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
