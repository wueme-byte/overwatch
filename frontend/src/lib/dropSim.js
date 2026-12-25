// Выдуманный выпуск для пристрелки (25.12.2026): номера выходят один за другим с заданной скоростью,
// в нужный момент уходит выстрел, и дальше видно, кому какой номер достался. Чистая логика, без экрана.
import { shoot } from './sniperRange'

export const LAST = 999999                 // шесть цифр
const LEAD = 7                             // с — далёкий или прошедший номер: перематываем, чтобы он подошёл через столько
const LAND_GAP = 0.13                      // с — номера после выстрела показываем не быстрее: иначе не разглядеть
const SLOW = [0.45, 0.22]                    // с — перед самой целью и за номер до неё: момент истины
const KEEP = 60                            // строк в терминале

export const newDrop = () => ({ n: 0, wait: 0, id: 0, lines: [], aim: null, landing: null, result: null, from: 0, shots: 0 })   // from — где взвели, shots — сколько раз стреляли

function say(s, line) {
  s.id++
  s.lines = [...s.lines, { id: s.id, at: Date.now(), ...line }].slice(-KEEP)
}

/** Прицелиться в любой номер от 2: до далёкого или уже прошедшего выпуск перематываем. false — уже целимся. */
export function arm(s, { target, shots, early, rate, heat }) {
  if (s.aim || target < 2 || target > LAST) return false
  const soon = Math.min(early, target - 2)                  // у самых первых номеров ждать некого
  const from = Math.max(0, target - 1 - soon - Math.ceil(rate * LEAD))
  if (s.n < from || s.n >= target - 1 - soon) {
    s.n = from
    say(s, { kind: 'note', text: from ? `skip to #${from}` : 'new drop' })
  }
  s.aim = { target, shots, early: soon, rate, heat }
  s.result = null
  s.from = s.n
  say(s, { kind: 'note', text: `target #${target}, ${shots} ${shots === 1 ? 'gift' : 'gifts'} ready` })
  return true
}

function land(s) {                         // следующий номер после выстрела
  const { target } = s.aim, { mine, until } = s.landing
  s.n++
  const own = mine.includes(s.n)
  say(s, { kind: own ? (s.n === target ? 'hit' : 'mine') : s.n === target ? 'lost' : 'craft', n: s.n })
  if (s.n < until) return
  const hit = mine.includes(target)
  say(s, { kind: hit ? 'won' : 'fail', text: hit ? `#${target} caught!` : `#${target} missed` })
  s.result = { target, hit, mine }
  s.aim = s.landing = null
}

/** Прошло dt секунд. rate — номеров в секунду. */
export function tick(s, dt, rate, rnd = Math.random) {
  s.wait -= dt
  while (s.wait <= 0) {
    if (s.landing) { land(s); s.wait += SLOW[s.aim?.target - s.n - 1] ?? LAND_GAP; continue }
    if (s.n >= LAST) { s.n = 0; say(s, { kind: 'note', text: 'new drop' }) }
    s.n++
    say(s, { kind: 'craft', n: s.n })
    s.wait += -Math.log(1 - rnd()) / rate                    // паузы неровные, как у живых людей
    if (s.aim && s.n >= s.aim.target - 1 - s.aim.early) {
      const mine = shoot(s.aim, rnd)
      say(s, { kind: 'shot', text: `SHOT: ${s.aim.shots} ${s.aim.shots === 1 ? 'gift' : 'gifts'}` })
      s.shots++
      s.landing = { mine, until: Math.max(s.aim.target, ...mine) }
      s.wait = 0.35
    }
  }
}
