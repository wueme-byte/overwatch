import { strikeList } from '../../api/strike'
import { numberSniperMe } from '../../api/numberSniper'
import { canWatch, listWatches } from '../../api/watches'
import { isWaiting, isWorking } from './strike/orders'

/* Данные экрана Equipment грузятся заранее (26.12.2026): главная просит их, как только карточка Equipment встала в
   центр, экран берёт готовое и обновляет в фоне. Раньше кнопка Number Sniper появлялась последней и ряд прыгал:
   за подарками и звёздами сервер ходит в Telegram.
   Значение: undefined — ещё не знаем, null — раздел этому человеку закрыт или не ответил. */
const FRESH_MS = 20_000          // моложе — второй раз не спрашиваем
const LOADERS = {
  strike: async () => {
    const d = await strikeList(), at = Date.now()
    return { ...d, at, armed: d.strikes.filter(x => isWorking(x, at) && !isWaiting(x, { ...d, at })).length }
  },
  numbers: numberSniperMe,
  watches: listWatches,
}
const saved = {}, flying = {}

export const known = name => saved[name]?.data
export const remember = (name, data) => { if (data !== undefined) saved[name] = { data, at: saved[name]?.at || 0 } }

/** Свежие данные с сервера. Не вышло — прежние, если они были; закрыто (401, 403) — null. */
export async function load(name) {
  try {
    const data = await LOADERS[name]()
    saved[name] = { data, at: Date.now() }
  } catch (e) {
    if (e.status === 401 || e.status === 403 || !saved[name]) saved[name] = { data: null, at: 0 }
  }
  return saved[name].data
}

/** То же, но недавнее не спрашиваем снова, а запрос, который уже идёт, — один на всех. */
export function loadSoon(name) {
  if (saved[name] && Date.now() - saved[name].at < FRESH_MS) return Promise.resolve(saved[name].data)
  flying[name] ??= load(name).finally(() => { delete flying[name] })
  return flying[name]
}

/** Всё, что видно на экране сразу; заодно файлы экранов и шрифты кнопок. */
export default function preloadEquipment() {
  import('./number-sniper').catch(() => {})
  import('./StrikeScreen').catch(() => {})
  for (const f of ['VT323', 'Saira Stencil One', 'Chakra Petch']) document.fonts?.load(`16px '${f}'`).catch(() => {})
  return Promise.all(Object.keys(LOADERS).filter(n => n !== 'watches' || canWatch()).map(loadSoon))
}
