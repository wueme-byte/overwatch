// Пристрелка Number Sniper (25.12.2026): математика выстрела на выдуманном счётчике, без сервера.
// Та же формула, что в gift-sniper (snipe/aim.py, hit_chance): пока выстрел долетает, чужие берут
// номера по Пуассону; номер сразу после чужого у нас могут увести (heat), внутри своей очереди — почти нет.
const DELAYS = [0.05, 0.08, 0.12, 0.18, 0.28]   // с — от выстрела до выдачи номера, пока нет своих замеров
const SPACING = 0.012                           // с — между номерами соседних подарков очереди
const REACTION = 0.12                           // с — за столько отвечает чужой бот
export const MAX_SHOTS = 8
export const MAX_EARLY = 30

const stolen = (heat, j) => (j === 1 ? heat : heat * Math.min(1, SPACING / REACTION))

function poisson(mean, k) {
  let p = Math.exp(-mean)
  for (let i = 1; i <= k; i++) p *= mean / i
  return p
}

/** Шанс поймать цель: стреляем, когда до номера перед ней осталось early чужих. */
export function hitChance({ early, shots, rate, heat }) {
  let p = 0
  for (const delay of DELAYS) {
    for (let j = 1; j <= Math.min(shots, early + 1); j++) {
      p += poisson(rate * (delay + SPACING * (j - 1)), early + 1 - j) * (1 - stolen(heat, j)) / DELAYS.length
    }
  }
  return Math.min(p, 1)
}

/** Лучший момент для выстрела при этих настройках. */
export function bestEarly({ shots, rate, heat }) {
  let best = 0, top = -1
  for (let early = 0; early <= MAX_EARLY; early++) {
    const p = hitChance({ early, shots, rate, heat })
    if (p > top + 1e-9) { best = early; top = p }
  }
  return best
}

function arrivals(mean, rnd) {                  // сколько чужих успело за это время
  let n = 0
  for (let t = -Math.log(1 - rnd()); t < mean; t -= Math.log(1 - rnd())) n++
  return n
}

/** Один выстрел: какие номера достались нашим подаркам. */
export function shoot({ target, early, shots, rate, heat }, rnd = Math.random) {
  const delay = DELAYS[Math.floor(rnd() * DELAYS.length)]
  let n = target - 1 - early + arrivals(rate * delay, rnd)
  const mine = []
  for (let j = 1; j <= shots; j++) {
    if (j > 1) n += arrivals(rate * SPACING, rnd)
    if (n + 1 === target && rnd() < stolen(heat, j)) n++      // цель увели прямо перед нами
    mine.push(++n)
  }
  return mine
}
