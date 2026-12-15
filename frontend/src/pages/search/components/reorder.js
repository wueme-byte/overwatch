// Переезд карточки на новое место после смены цены (выбран 04.12.2026, вариант R2):
// изменившаяся карточка приподнимается над списком, перелетает и «приземляется»,
// остальные расступаются. Приём FLIP: запоминаем, где карточки стояли (snapshot),
// React перерисовывает список в новом порядке, а flip() плавно ведёт каждую
// карточку со старого места на новое.

const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
const price = x => Number(x.price_ton)

/**
 * Куда встаёт карточка addr после смены цены. Чистая функция, без DOM.
 *   items    — список на экране (порядок = порядок карточек);
 *   isLiving — карточка не доигрывает SOLD/BURN (такие в расчёт не берём);
 *   hasPrev  — до этой страницы есть ещё страницы;
 *   nextPrice — цена первого лота после последней карточки (null — дальше лотов нет).
 * Возвращает { leave: true } — карточке место на другой странице,
 * { items } — новый порядок (тот же массив, если двигать некуда).
 */
export function placeByPrice(items, addr, isLiving, { hasPrev, nextPrice }) {
  const card = items.find(x => x.nft_address === addr)
  if (!card) return { items }
  const p = price(card)
  const others = items.filter(x => x !== card)
  const living = others.filter(isLiving)
  if (!living.length) return { items }
  if (hasPrev && p < price(living[0])) return { leave: true }
  if (nextPrice != null && p > nextPrice && p > price(living[living.length - 1])) return { leave: true }
  // встаём перед первой живой карточкой дороже нас (при равной цене — после неё)
  const after = living.find(x => price(x) > p)
  const idx = after ? others.indexOf(after) : others.indexOf(living[living.length - 1]) + 1
  const next = [...others.slice(0, idx), card, ...others.slice(idx)]
  return next.every((x, i) => x === items[i]) ? { items } : { items: next }
}

/**
 * Куда встаёт НОВЫЙ лот (этап 3, 15.12.2026). Чистая функция, без DOM.
 *   items, isLiving — как у placeByPrice; hasPrev — до этой страницы есть ещё страницы;
 *   pageSize — сколько карточек на странице; hasNext — после этой страницы есть ещё лоты.
 * null — лоту не место на этой странице (уже есть такой подарок; дешевле начала не первой
 * страницы; дороже последней карточки полной страницы). Иначе { before: адрес карточки, перед
 * которой встать (null — в конец), pushOut: адрес последней карточки, которую выдавливает (или null) }.
 */
export function placeNew(items, lot, isLiving, { hasPrev, hasNext = false, pageSize }) {
  if (items.some(x => x.nft_address === lot.nft_address || x.name === lot.name)) return null
  const p = price(lot)
  const living = items.filter(isLiving)
  if (hasPrev && living.length && p < price(living[0])) return null
  const full = living.length >= pageSize
  const last = living[living.length - 1]
  if (full && last && p >= price(last)) return null
  // перед первой живой дороже (при равной цене — после неё)
  const after = living.find(x => price(x) > p)
  if (!after && hasNext) return null              // дороже всех на странице, а дальше есть лоты — не наш
  return { before: after ? after.nft_address : null, pushOut: full && last ? last.nft_address : null }
}

// что двигается: карточки (data-addr) и всё, что стоит под ними (data-flip, например Pager)
const MOVABLE = '[data-addr], [data-flip]'
const idOf = el => el.dataset.addr || el.dataset.flip

/**
 * Следующие лоты после последней живой карточки экрана: самые дешёвые из выдачи (pool),
 * которых нет на экране и которые не дешевле последней карточки. Выбираем ПО ЦЕНЕ, а не по
 * месту в выдаче: после смены цены порядок на экране свежее выдачи сервера (она обновляется
 * раз в 5 мин), и «следующий после последней» по месту мог не найтись — на странице оставалась
 * дыра (тест 04.12.2026: 14 карточек вместо 15). Новые лоты дешевле экрана сюда не попадают —
 * посреди просмотра наверх ничего не вставляем.
 * pageStart — откуда брать, если живых карточек не осталось (начало текущей страницы в pool).
 */
export function nextLots(pool, list, isLiving, count, pageStart = 0) {
  const shown = new Set(list.map(x => x.nft_address))
  const living = list.filter(isLiving)
  const free = x => !shown.has(x.nft_address) && isLiving(x)
  if (!living.length) return pool.slice(pageStart).filter(free).slice(0, count)
  const lastPrice = price(living[living.length - 1])
  return pool.filter(x => free(x) && price(x) >= lastPrice).slice(0, count)
}

// где сейчас стоит каждая карточка
export function snapshot(root) {
  const at = new Map()
  root?.querySelectorAll(MOVABLE).forEach(el => at.set(idOf(el), el.getBoundingClientRect().top))
  return at
}

// Плавно довести карточки от старых мест (before) до новых.
//   lifted — та, что перелетает (смена цены); quick — просто закрыть дыру от ушедшей.
// Двигаем только transform/scale/opacity — их телефон рисует без перерисовки страницы.
// У перелетающей полёт (translate) и подъём (scale + слой тени) — отдельные анимации,
// каждая со своей мягкой кривой: так нет переломов на старте и при посадке.
const FLY_MS = 1000
export function flip(root, before, { lifted = null, color = '#fff', quick = false } = {}) {
  if (!root || reduceMotion()) return
  // сначала все замеры, потом все записи: раньше чтение позиции шло вперемешку с записью стилей
  // (zIndex, слой тени), и каждое следующее чтение заставляло браузер пересчитать раскладку
  // (O(N) пересчётов вместо одного; perf-аудит 10.12)
  const moves = []
  root.querySelectorAll(MOVABLE).forEach(el => {
    const was = before.get(idOf(el))
    if (was != null) moves.push([el, was - el.getBoundingClientRect().top])
  })
  moves.forEach(([el, dy]) => {
    if (lifted && idOf(el) === lifted) {
      el.style.zIndex = '5'
      el.style.willChange = 'transform'
      // тень и обводка цветом — готовый слой, меняется только его прозрачность
      const shade = document.createElement('div')
      shade.dataset.fx = '1'
      Object.assign(shade.style, {
        position: 'absolute', inset: '0', borderRadius: '16px', pointerEvents: 'none', opacity: '0',
        boxShadow: `0 16px 28px -6px rgba(0,0,0,.8), 0 0 0 1px ${color}, 0 0 14px -2px ${color}`,
      })
      el.prepend(shade)
      const lift = [{ offset: 0 }, { offset: 0.22 }, { offset: 0.78 }, { offset: 1 }]
      const fly = el.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }],
        { duration: FLY_MS, easing: 'cubic-bezier(.45,.05,.25,1)' })
      el.animate(lift.map((k, i) => ({ ...k, scale: i === 1 || i === 2 ? '1.03' : '1' })),
        { duration: FLY_MS, easing: 'ease-in-out' })
      shade.animate(lift.map((k, i) => ({ ...k, opacity: i === 1 || i === 2 ? 1 : 0 })),
        { duration: FLY_MS, easing: 'ease-in-out' })
      fly.finished.catch(() => {}).then(() => {
        shade.remove()
        el.style.zIndex = ''
        el.style.willChange = ''
        // посадка: чуть пружинит
        el.animate([{ scale: '1' }, { scale: '.985', offset: 0.45 }, { scale: '1' }], { duration: 280, easing: 'ease-out' })
      })
    } else if (dy && quick) {
      el.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }],
        { duration: 400, easing: 'cubic-bezier(.4,0,.2,1)' })
    } else if (dy) {
      // соседи расступаются вместе с ней: то же время, чуть позже старт,
      // в конце крошечный перелёт и возврат — как на пружинке
      el.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }],
        { duration: FLY_MS - 150, delay: 150, easing: 'cubic-bezier(.3,1.18,.45,1)', fill: 'backwards' })
    }
  })
}

/**
 * Очередь переездов: по одной карточке, с шагом STEP_MS. Карточка едет не раньше,
 * чем доиграет её эффект цены, и не пока палец на экране или идёт прокрутка —
 * чтобы карточка не уехала из-под пальца. Сам переезд — move(addr), его даёт экран вместе с карточкой.
 */
const STEP_MS = 300
export class MoveQueue {
  constructor() {
    this.q = []
    this.timer = 0
    this.down = false
    this.until = 0
  }
  add(addr, afterMs, move) {
    this.q = this.q.filter(m => m.addr !== addr)
    this.q.push({ addr, move, readyAt: Date.now() + afterMs })
    this.kick(0)
  }
  clear() { this.q = []; clearTimeout(this.timer) }
  touchStart() { this.down = true }
  touchEnd() { this.down = false; this.until = Date.now() + 400 }
  scrolled() { this.until = Math.max(this.until, Date.now() + 500) }
  kick(ms) { clearTimeout(this.timer); this.timer = setTimeout(() => this.run(), ms) }
  run() {
    if (!this.q.length) return
    const now = Date.now()
    const wait = Math.max(this.q[0].readyAt - now, this.down ? STEP_MS : this.until - now, 0)
    if (wait > 0) { this.kick(wait); return }
    const { addr, move } = this.q.shift()
    Promise.resolve().then(() => move(addr)).catch(() => {}).then(() => this.kick(STEP_MS))
  }
}
