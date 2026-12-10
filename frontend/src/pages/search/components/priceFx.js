// Эффект смены цены на карточке (выбран 04.12.2026, макет «Итог · хил и удар»):
//   + цифры цены перелистываются как на табло, плашка «▼ 0.45» выскакивает щелчком,
//     а по новому Best Price один раз пробегает блик (rollDigits, popIn, shine).
//   подешевел — зелёный «хил»: стайка мелких стрелок мягко всплывает вверх, снизу свечение;
//   подорожал — красный «удар»: несколько крупных стрелок резко бьют сверху,
//               карточка вспыхивает красным и вздрагивает.
// Как и в fate.js, работаем прямо с DOM карточки через Web Animations; слой эффекта
// живёт только на время анимации.

export const HEAL_MS = 1800   // после этого карточка может переезжать
export const BAM_MS = 900

const GREEN = '#22c55e'
const RED = '#ef4444'

// x — % ширины, s — размер px, d — задержка мс, o — яркость, w — покачивание px
const HEAL = [
  { x: 6, s: 9, d: 0, o: 0.6, w: 3 }, { x: 16, s: 13, d: 220, o: 0.85, w: -4 }, { x: 27, s: 7, d: 80, o: 0.5, w: 2 },
  { x: 38, s: 11, d: 350, o: 0.75, w: -3 }, { x: 49, s: 15, d: 120, o: 0.9, w: 4 }, { x: 60, s: 8, d: 440, o: 0.55, w: -2 },
  { x: 70, s: 12, d: 40, o: 0.8, w: 3 }, { x: 80, s: 16, d: 280, o: 0.95, w: -4 }, { x: 89, s: 9, d: 500, o: 0.6, w: 2 },
  { x: 95, s: 11, d: 160, o: 0.7, w: -3 },
]
const BAM = [
  { x: 12, s: 16, d: 60 }, { x: 34, s: 22, d: 0 }, { x: 56, s: 18, d: 100 }, { x: 76, s: 24, d: 30 }, { x: 92, s: 14, d: 120 },
]

const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

function arrow(color, size, down) {
  const ns = 'http://www.w3.org/2000/svg'
  const svg = document.createElementNS(ns, 'svg')
  svg.setAttribute('viewBox', '0 0 12 12')
  svg.setAttribute('width', size)
  svg.setAttribute('height', size)
  const p = document.createElementNS(ns, 'path')
  p.setAttribute('d', down ? 'M6 11 L11 3 H1 Z' : 'M6 1 L11 9 H1 Z')
  p.setAttribute('fill', color)
  svg.appendChild(p)
  Object.assign(svg.style, { position: 'absolute', display: 'block', opacity: '0' })
  return svg
}

// dir: 'down' — подешевел, 'up' — подорожал
export async function playPriceFx(host, dir) {
  if (!host || reduceMotion()) return
  const ov = document.createElement('div')
  ov.dataset.fx = '1'
  Object.assign(ov.style, { position: 'absolute', inset: '0', borderRadius: '16px', overflow: 'hidden', pointerEvents: 'none', zIndex: 3 })
  host.appendChild(ov)
  const anims = []

  if (dir === 'down') {
    const glow = document.createElement('div')
    Object.assign(glow.style, { position: 'absolute', inset: '0', background: 'radial-gradient(120% 90% at 50% 120%, rgba(34,197,94,.45), transparent 65%)', opacity: '0' })
    ov.appendChild(glow)
    anims.push(glow.animate([{ opacity: 0 }, { opacity: 1, offset: 0.3 }, { opacity: 0 }], { duration: HEAL_MS, easing: 'ease' }))
    for (const a of HEAL) {
      const el = arrow(GREEN, a.s, false)
      Object.assign(el.style, { left: `${a.x}%`, bottom: '-14px' })
      ov.appendChild(el)
      anims.push(el.animate([
        { transform: 'translateY(0) scale(.5)', opacity: 0 },
        { opacity: a.o, offset: 0.25 },
        { transform: `translateY(-48px) translateX(${a.w}px) scale(1)`, offset: 0.6 },
        { transform: 'translateY(-82px) scale(.8)', opacity: 0 },
      ], { duration: 1700, delay: a.d, easing: 'cubic-bezier(.2,.7,.3,1)', fill: 'both' }))
    }
  } else {
    for (const a of BAM) {
      const el = arrow(RED, a.s, true)
      Object.assign(el.style, { left: `${a.x}%`, top: '-24px' })
      ov.appendChild(el)
      anims.push(el.animate([
        { transform: 'translateY(0) scale(1.1)', opacity: 1 },
        { transform: 'translateY(46px) scale(1)', opacity: 1, offset: 0.8 },
        { transform: 'translateY(54px) scale(1.6)', opacity: 0 },
      ], { duration: 420, delay: a.d, easing: 'cubic-bezier(.55,0,1,.45)', fill: 'both' }))
    }
    const flash = document.createElement('div')
    Object.assign(flash.style, { position: 'absolute', inset: '0', borderRadius: '16px', background: 'rgba(239,68,68,.55)', boxShadow: `inset 0 0 0 2px ${RED}`, opacity: '0' })
    ov.appendChild(flash)
    anims.push(flash.animate([{ opacity: 0.9 }, { opacity: 0 }], { duration: 500, delay: 300, easing: 'ease-out', fill: 'both' }))
    anims.push(host.animate([
      { transform: 'none' }, { transform: 'translateX(-5px) rotate(-.6deg)', offset: 0.2 },
      { transform: 'translateX(5px) rotate(.6deg)', offset: 0.4 }, { transform: 'translateX(-3px)', offset: 0.6 },
      { transform: 'translateX(2px)', offset: 0.8 }, { transform: 'none' },
    ], { duration: 380, delay: 300, easing: 'cubic-bezier(.36,.07,.19,.97)' }))
  }

  await Promise.allSettled(anims.map(a => a.finished))
  ov.remove()
}

export const priceColor = dir => (dir === 'down' ? GREEN : RED)


// цифры бегут от старой цены к новой, как на табло (React потом пишет ту же новую цену)
// копейки в цене: мельче и тише целой части (ListingCard рисует цену так же)
export const DEC_STYLE = { fontSize: '.68em', opacity: 0.62, marginLeft: 1 }

// Цифры цены перелистываются, как на табло котировок: подорожал — новые цифры приходят
// снизу и уходят вверх, подешевел — падают сверху. Листаются только изменившиеся разряды,
// волной слева направо. Текст цены пишет React — мы на время анимации делаем его прозрачным
// и кладём поверх слой ТОЙ ЖЕ разметки (целая часть + мелкие копейки), где изменившаяся
// цифра — окошко с лентой из двух цифр. Окошко — inline-block с невидимой новой цифрой внутри
// (она держит ширину и базовую линию), лента поверх неё absolute и обрезается clip-path:
// так мелкие копейки стоят на одной линии с крупными цифрами. Двигается только transform.
const ROLL_MS = 520
const ROLL_STEP = 45
export function rollDigits(el, from, to, dir) {
  if (!el || reduceMotion() || from === to) return
  const n = Math.max(from.length, to.length)
  const a = from.padStart(n), b = to.padStart(n)
  const roll = document.createElement('span')
  Object.assign(roll.style, {
    position: 'absolute', right: '0', top: '0', lineHeight: '1.2', color: '#ffffff',
    whiteSpace: 'pre', pointerEvents: 'none', fontVariantNumeric: 'tabular-nums',
  })
  const intPart = document.createElement('span')
  const decPart = document.createElement('span')
  Object.assign(decPart.style, { fontSize: DEC_STYLE.fontSize, opacity: String(DEC_STYLE.opacity), marginLeft: `${DEC_STYLE.marginLeft}px` })
  roll.append(intPart, decPart)
  let k = 0
  const anims = []
  for (let i = 0; i < n; i++) {
    const part = i >= n - 3 ? decPart : intPart      // последние 3 знака — «.15»
    if (a[i] === b[i]) { part.append(b[i]); continue }
    const cell = document.createElement('span')
    Object.assign(cell.style, { position: 'relative', display: 'inline-block', clipPath: 'inset(0)' })
    const hold = document.createElement('span')
    hold.style.visibility = 'hidden'
    hold.textContent = b[i] === ' ' ? '\u00a0' : b[i]
    const strip = document.createElement('span')
    Object.assign(strip.style, { position: 'absolute', left: '0', top: '0', width: '100%' })
    // подорожал: [старая, новая] и едем вверх; подешевел: [новая, старая] и едем вниз
    for (const ch of dir === 'up' ? [a[i], b[i]] : [b[i], a[i]]) {
      const line = document.createElement('span')
      Object.assign(line.style, { display: 'block', height: '1.2em', textAlign: 'center' })
      line.textContent = ch === ' ' ? '\u00a0' : ch
      strip.appendChild(line)
    }
    cell.append(hold, strip)
    part.appendChild(cell)
    const frames = dir === 'up'
      ? [{ transform: 'translateY(0)' }, { transform: 'translateY(-1.2em)' }]
      : [{ transform: 'translateY(-1.2em)' }, { transform: 'translateY(0)' }]
    anims.push(strip.animate(frames, { duration: ROLL_MS, delay: k++ * ROLL_STEP, easing: 'cubic-bezier(.25,1.25,.45,1)', fill: 'both' }))
  }
  // свечение (у Best Price) переносим на слой: у прозрачного текста оно осталось бы «призраком».
  // Берём из inline-стиля цены (BEST_PRICE_FONT), а не getComputedStyle: тот заставлял браузер
  // пересчитать стили посреди эффектов соседних карточек (perf-аудит 10.12)
  roll.style.textShadow = el.parentElement?.style.textShadow || ''
  el.style.color = 'transparent'
  el.style.textShadow = 'none'
  el.appendChild(roll)
  Promise.allSettled(anims.map(x => x.finished)).then(() => {
    roll.remove()
    el.style.color = ''
    el.style.textShadow = ''
  })
}

// плашка выскакивает с лёгким пружинистым щелчком
export function popIn(el) {
  if (!el || reduceMotion()) return
  el.animate([
    { transform: 'scale(.3)', opacity: 0 },
    { transform: 'scale(1.18)', opacity: 1, offset: 0.6 },
    { transform: 'scale(1)', opacity: 1 },
  ], { duration: 380, easing: 'ease-out' })
}

// блик по карточке, ставшей Best Price
export function shine(host) {
  if (!host || reduceMotion()) return
  const ov = document.createElement('div')
  ov.dataset.fx = '1'
  Object.assign(ov.style, { position: 'absolute', inset: '0', borderRadius: '16px', overflow: 'hidden', pointerEvents: 'none', zIndex: 3 })
  const band = document.createElement('div')
  Object.assign(band.style, {
    position: 'absolute', top: '-20%', bottom: '-20%', width: '45%',
    background: 'linear-gradient(100deg, transparent 0%, rgba(196,181,253,.0) 20%, rgba(237,233,254,.42) 50%, rgba(196,181,253,0) 80%, transparent 100%)',
    transform: 'translateX(-120%) skewX(-12deg)',
  })
  ov.appendChild(band)
  host.appendChild(ov)
  band.animate([{ transform: 'translateX(-120%) skewX(-12deg)' }, { transform: 'translateX(320%) skewX(-12deg)' }],
    { duration: 900, delay: 250, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'both' })
    .finished.catch(() => {}).then(() => ov.remove())
}
