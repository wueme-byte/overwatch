// Живой глаз Bot Buy (26.12.2026, выбор владельца): дышит, водит взглядом, в белке бегут объявления; волной от зрачка
// перетекает в подарки, которые ищет человек, и обратно. Всё из символов. Только рисование: ни сети, ни React.
const { sin, cos, abs, max, min, hypot, floor, round, PI, atan2 } = Math
const cl = v => max(0, min(1, v)), mix = (a, b, k) => a + (b - a) * k
const sm = (a, b, v) => { v = cl((v - a) / (b - a)); return v * v * (3 - 2 * v) }
const rnd = n => { const v = sin(n * 91.7 + 3.1) * 43758.5; return v - floor(v) }
const NAMES = ['HOARSE HORSE', 'LOOT BAG', 'TOY BEAR', 'SWISS WATCH', 'PLUSH PEPE', 'SIGNET RING', 'ASTRAL SHARD', 'SCARED CAT', 'LOL POP', 'JELLY BUNNY', 'CRYSTAL BALL', 'VICE CREAM', 'MYTH MASK']
const ROW = [...Array(40)].map((_, r) => {                      // узор белка: строки объявлений
  let s = ''
  for (let q = 0; s.length < 160; q++) s += `${NAMES[floor(rnd(r * 13 + q) * 13)]} #${floor(rnd(r * 7 + q * 3) * 99999)} ${(rnd(r + q * 5) * 600).toFixed(1)}   `
  return s
})
const RAMP = "'.:;=+*%#@@", OPEN = .582                         // от тёмного к яркому; высота глаза к полуширине
export const HOLD_EYE = 4.6, HOLD_IDLE = 10, HOLD_GIFT = 3.6, MOVE = 1.5         // с: смотрит глазом, держит подарок, превращается
const lid = x => OPEN * max(0, cos(PI * x / 2)) ** .92

/** Куда глаз поглядывает сам: быстро перевёл взгляд, задержался, посмотрел в другую сторону или на человека. */
export function glance(t) {
  const n = floor(t / 1.7 + .35 * sin(t * .5)), side = rnd(n + 11)
  return side < .28 ? [0, 0] : [(rnd(n) < .5 ? -1 : 1) * (.20 + .16 * side), (rnd(n + 5) - .5) * .20]
}

/** Клетка глаза: [r, g, b, яркость, символ (0 — по яркости), подложка]. */
function eyeCell(x, y, t, o, small) {
  const L = lid(x), blink = 1 - max(0, 1 - abs((t % 5.2) - 3.6) / .13), am = abs(x) ** 1.7
  const V = [mix(150, 255, am), mix(90, 180, am), mix(255, 70, am)]           // фиолетовый, к уголкам янтарный
  if (o.off) {                                                               // спит: веко опущено, чуть дышит
    const line = -L * .40, breath = .5 + .5 * sin(t * 1.1)
    if (abs(y - line) < (small ? .062 : .03) && L > .08) return [mix(214, 255, am), mix(190, 206, am), mix(255, 120, am), .95, '=', .45]
    const k = y > line ? .34 + .34 * cl(1 - (L - y) / .5) + .05 * breath : .30
    return [V[0] * k, V[1] * k, V[2] * k, k, 0, .40]
  }
  const up = mix(-L * .42, L, cl(blink)), lo = -L, band = (small ? .165 : .125) * (.35 + .65 * cl(L / .25))
  if (y > up - band || y < lo + band) {                                      // веки
    const edge = y > up + .01 ? .34 + .16 * sin(y * 60) : .92 + .30 * sin((y - (y > 0 ? up : lo)) * 30 + 1.2), k = (y > 0 ? 1 : .72) * edge
    return [V[0] * k * 1.05, V[1] * k * 1.05, V[2] * k * 1.05, k, 0, .34]
  }
  const dx = x - o.gx, dy = y - o.gy, r = hypot(dx, dy), ri = .405, rp = .165 + .018 * sin(t * 2) + o.green * .05
  if (r < rp) {                                                              // зрачок
    const h = cl(1 - r / (rp * .62))
    return h > .12 ? [mix(120, 255, h), mix(80, 250, h), 255, h, h > .55 ? '@' : 0, .5 * h] : [46, 26, 84, .12, '.', .10]
  }
  if (r < ri) {                                                              // радужка
    if (hypot(dx - .17, dy - .17) < .062) return [240, 232, 255, 1, '@', .6]
    const a = atan2(dy, dx), q = (r - rp) / (ri - rp), flow = .5 + .5 * sin(a * 3 - t * 2.1 + q * 7)
    const k = (.42 + .40 * (.66 + .34 * sin(a * 26 + sin(a * 7) * 2)) + .30 * flow) * (q > .86 ? 1.35 : 1)
    const R = mix(mix(150, 64, q), 56, flow * .5), G = mix(mix(62, 140, q), 224, flow * .45 * q), B = mix(244, 240, q)
    return [mix(R, 60, o.green) * k, mix(G, 255, o.green) * k, mix(B, 150, o.green) * k, k, 0, .30]
  }
  // белок: по нему бегут объявления
  const row = round((y + 1) / (small ? .113 : .05)), sp = (row % 2 ? 1 : -1) * (2.2 + 3 * rnd(row)), sh = cl((L - abs(y)) / .2)
  const c = ROW[row % 40][((floor((x + 1) / (small ? .07 : .031) + t * sp) % 160) + 160) % 160]
  return rnd(floor(t * 2 + rnd(row) * 7) + row * 3 + floor(x * 9)) > .965
    ? [77, 255, 154, .8, c, 0] : [92 * sh + 34, 78 * sh + 28, 178 * sh + 54, .4, c, 0]
}

function coarse(cells, w, h) {                                 // маленький глаз на кнопке: клетки крупнее
  const m = new Map()
  for (const c of cells) {
    const i = round(c[0] / w), j = round(c[1] / h), e = m.get(`${i}_${j}`) || [i * w, j * h, 0, 0, 0, 0, 0, 0, 0, 0]
    for (let n = 2; n < 9; n++) e[n] += c[n]
    e[9]++
    m.set(`${i}_${j}`, e)
  }
  return [...m.values()].filter(e => e[9] > 1).map(e => [e[0], e[1], ...e.slice(2, 9).map(v => v / e[9])])
    .sort((a, b) => b[1] - a[1] || a[0] - b[0])
}

/** box: w, h — поле в условных точках; cy — центр глаза; eye и gift — полуширина глаза и подарка; small — на кнопке.
    onForm(i, got) — во что глаз превратился: 0 — глаз, i — подарок номер i; got — это только что купленный. */
export function createEye(cv, { w, h, cy, eye, gift, small = false, onForm }) {
  const g = cv.getContext('2d'), cx = w / 2, ew = small ? .07 : .031, eh = small ? .113 : .05
  const cw = small ? .082 : 2 / 54, ch = cw * 1.62
  const E = []
  for (let y = .6; y > -.6; y -= eh) for (let x = -1 + ew / 2; x < 1; x += ew) if (abs(y) < lid(x) + .004) E.push([x, y])
  let forms = [], rest = HOLD_EYE, off = false, won = 0, want = null, look = null, lookAt = -9
  let from = 0, to = 0, since = null, k = 0, told = '', gx = 0, gy = 0, px = 0, py = 0
  const size = i => (i ? forms[i - 1].length : E.length)
  const pickAt = (i, n, total) => min(size(i) - 1, floor(n * size(i) / total))

  function advance(t) {
    since ??= t - MOVE
    if (off || t - since < MOVE) return
    const stay = to ? HOLD_GIFT : rest
    const next = want ?? (t - since > MOVE + stay ? (to + 1) % (forms.length + 1) : to)
    want = null
    if (next !== to) { from = to; to = next; since = t }
  }

  return {
    set(next) {                                              // { shapes, off, won, idle — заказов нет: больше смотрит, реже превращается }
      if (next.idle !== undefined) rest = next.idle ? HOLD_IDLE : HOLD_EYE
      if (next.shapes) { forms = next.shapes.map(s => (small ? coarse(s, cw, ch) : s)); from = to = 0; since = want = null }
      if (next.off !== undefined && next.off !== off) { off = next.off; from = to = 0; since = null }
      if (next.won !== undefined) { won = next.won; if (won) want = won }
    },
    want(i) { want = i },
    look(x, y, t) { look = [x, y]; lookAt = t },
    /** Кадр: t — секунды, scale — точек холста на условную точку. */
    draw(t, scale) {
      if (scale !== k) {
        k = scale
        cv.width = round(w * k)
        cv.height = round(h * k)
        g.setTransform(k, 0, 0, k, 0, 0)
        g.textAlign = 'center'
        g.textBaseline = 'middle'
      }
      advance(t)
      const a = from, b = to, p0 = (t - since) / MOVE, held = t - since - MOVE, turning = p0 < 1
      const eyes = look && t - lookAt < 1.6, got = b > 0 && b === won && held > 0
      const news = `${p0 > .35 ? b : a}${got}`
      if (news !== told) { told = news; onForm?.(p0 > .35 ? b : a, got) }
      const [toX, toY] = eyes ? [look[0] * .42, look[1] * .13] : glance(t)
      gx = mix(gx, toX, small ? .30 : .22)
      gy = mix(gy, toY, small ? .30 : .22)
      px = mix(px, eyes ? look[0] : 0, .12)
      py = mix(py, eyes ? look[1] : 0, .12)
      const o = { off, gx, gy, green: turning && !a ? sm(0, .2, p0) : !b && forms.length && held > rest - .6 ? sm(rest - .6, rest, held) : 0 }
      const yaw = .52 * sin(t * 1.25) * (eyes ? .5 : 1) + px * .45, cs = cos(yaw), sn = sin(yaw)
      g.clearRect(0, 0, w, h)
      if (!off) {                                            // свет из глубины
        const has = (a ? 1 - cl(p0) : 0) + (b ? cl(p0) : 0), q = g.createRadialGradient(cx, cy, 0, cx, cy, eye * 1.15)
        q.addColorStop(0, got ? `rgba(77,255,154,${.34 * sm(0, .4, held)})` : `rgba(139,92,246,${.16 + .20 * has})`)
        q.addColorStop(1, 'rgba(0,0,0,0)')
        g.fillStyle = q
        g.fillRect(0, 0, w, h)
      }
      const total = turning ? max(size(a), size(b)) : size(b)   // собрано — рисуем только свои клетки
      const place = (form, i) => {                             // [x, y, z, клетка, ширина, высота]
        if (!form) { const c = E[pickAt(0, i, total)]; return [c[0] * eye, c[1] * eye, 0, eyeCell(c[0], c[1], t, o, small), ew * eye, eh * eye] }
        const c = forms[form - 1][pickAt(form, i, total)]
        const x = c[0] * cs + c[2] * sn, z = -c[0] * sn + c[2] * cs, nx = c[3] * cs + c[5] * sn, nz = -c[3] * sn + c[5] * cs
        const wave = .5 + .5 * sin(c[0] * 4 + c[1] * 5 - t * 2.6), light = (.60 + .50 * max(0, nx * -.35 + c[4] * .45 + nz * .70) + .20 * wave * wave) * 1.2
        const r = c[6] * light + 16 + wave * 14, gr = c[7] * light + 10, bl = c[8] * light + 22 + wave * 26, near = 3.6 / (3.6 - z) * gift
        const letter = rnd(i * 3.3 + floor(t * 1.5 + rnd(i) * 8)) < .2 ? ROW[i % 40][i % 97] : 0
        return [x * near + px * gift * (.05 + .12 * z), c[1] * near + gift * .03 * sin(t * 1.6) + py * gift * (.03 + .08 * z), z,
          [r, gr, bl, (r * .3 + gr * .59 + bl * .11) / 255, letter, .42], cw * near, ch * near]
      }
      const cells = []
      for (let i = 0; i < total; i++) {
        if (!turning) { cells.push(place(b, i)); continue }
        const e = E[pickAt(0, i, total)], d = hypot(e[0], e[1]) * .42 + rnd(i) * .12, p = sm(d * .9, d * .9 + .5, p0)
        if (p <= 0 || p >= 1) { cells.push(place(p <= 0 ? a : b, i)); continue }
        const A = place(a, i), B = place(b, i), s = sin(p * PI), turn = s * (rnd(i + 7) - .5) * 1.5, ca = cos(turn), sa = sin(turn)
        const x = mix(A[0], B[0], p), y = mix(A[1], B[1], p), f = 1 + s * (.10 + .34 * rnd(i + 3)), c = A[3], n = B[3]
        cells.push([(x * ca - y * sa) * f, (x * sa + y * ca) * f, s + mix(A[2], B[2], p),
          [mix(c[0], n[0], p) + s * 46, mix(c[1], n[1], p) + s * 30, mix(c[2], n[2], p) + s * 90, mix(c[3], n[3], p), p < .5 ? c[4] : n[4], .5 * (1 - s) * mix(c[5], n[5], p)],
          mix(A[4], B[4], p), mix(A[5], B[5], p)])
      }
      cells.sort((x, y) => x[2] - y[2])
      // в полёте один размер шрифта на кадр: смена шрифта на телефоне дорогая
      const fly = turning ? round(mix(a ? ch * gift : eh * eye, b ? ch * gift : eh * eye, p0) * 2) / 2 : 0
      let font = 0
      for (const [x0, y0, , c, cwPx, chPx] of cells) {
        const x = cx + x0, y = cy - y0, f = fly || round(chPx * 2) / 2
        if (c[5] > .02) { g.fillStyle = `rgb(${c[0] * c[5] | 0},${c[1] * c[5] | 0},${c[2] * c[5] | 0})`; g.fillRect(x - cwPx / 2 - .25, y - chPx / 2 - .25, cwPx + .5, chPx + .5) }
        const s = c[4] || RAMP[max(1, min(10, floor(c[3] * 10)))]
        if (s === ' ') continue
        if (f !== font) { g.font = `700 ${f}px 'JetBrains Mono', monospace`; font = f }
        g.fillStyle = `rgb(${min(255, c[0]) | 0},${min(255, c[1]) | 0},${min(255, c[2]) | 0})`
        g.fillText(s, x, y)
      }
    },
  }
}

/** Маленький подарок из символов в строке заказа; поле 44 × 44. */
export function drawMini(cv, cells, dpr) {
  const g = cv.getContext('2d'), w = 1.41, h = w * 1.5, m = new Map()
  cv.width = cv.height = 44 * dpr
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.textAlign = 'center'
  g.textBaseline = 'middle'
  g.font = `700 ${w * 1.6}px 'JetBrains Mono', monospace`
  for (const c of cells) {
    const i = round(c[0] * 20 / w), j = round(c[1] * 20 / h), e = m.get(`${i}_${j}`) || [i, j, 0, 0, 0, 0]
    e[2] += c[6]; e[3] += c[7]; e[4] += c[8]; e[5]++
    m.set(`${i}_${j}`, e)
  }
  for (const [i, j, R, G, B, n] of m.values()) {
    const v = [R / n, G / n, B / n], x = 22 + i * w, y = 22 - j * h
    g.fillStyle = `rgb(${v.map(q => q * .6 | 0)})`
    g.fillRect(x - w / 2, y - h / 2, w + .3, h + .3)
    g.fillStyle = `rgb(${v.map(q => min(255, q * 1.15 + 20) | 0)})`
    g.fillText(RAMP[max(2, min(10, floor((v[0] * .3 + v[1] * .59 + v[2] * .11) / 25)))], x, y)
  }
}
