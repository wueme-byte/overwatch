import { apiFetch } from './base'
import { saveFilters, setLast } from './savedSearch'
import { initialLang } from '../pages/equipment/toolInfo'

// Слежки «Следить» (routes/watches.py на сервере). Кто это — по initData с подписью
// Telegram, поэтому всё POST: initData идёт в теле. Ошибка несёт status (401 — не из Telegram,
// 409 — уже 5 слежек).

export const MARKETS = ['GetGems', 'MRKT', 'Portals', 'Fragment', 'Telegram']

const initData = () => window.Telegram?.WebApp?.initData || null

/** Слежки можно ставить: открыто из Telegram (или локальная разработка). */
export const canWatch = () => !!initData() || import.meta.env.DEV

async function post(path, body = {}) {
  const res = await apiFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ init_data: initData(), ...body }),
  })
  if (!res.ok) {
    let detail = ''
    try { detail = (await res.json()).detail } catch { /* не JSON */ }
    const err = new Error(typeof detail === 'string' && detail ? detail : 'Something went wrong')
    err.status = res.status
    throw err
  }
  return res.json()
}

/** { items: [слежки], max: 5 } */
export const listWatches = () => post('/watches/list')

/** Сохранённый поиск: mode 'cheaper' | 'price' | 'any' (price — только для 'price').
 *  Инструмент (12.12): { tool: 'model' | 'black', collection, markets, backdrops?, params }. */
export const createWatch = w => post('/watches', { lang: initialLang(), ...w })

/** Язык сообщений бота = флаг на карточке инструмента (14.12): меняет его у всех слежек человека. */
export const setWatchLang = lang => post('/prefs/lang', { lang })

/** Включить / выключить все слежки одного инструмента (Turn off в карточке). */
export const setToolActive = (tool, active) => post('/watches/tool', { tool, active })

/** Последние срабатывания — список «Recent hits» в Equipment. */
export const listHits = () => post('/watches/hits')

export const setWatchActive = (id, active) => post(`/watches/${id}/state`, { active })

export const deleteWatch = id => post(`/watches/${id}/delete`)

/** Новые настройки той же слежки инструмента (EDIT в карточке инструмента, 14.12). */
export const updateWatch = (id, w) => post(`/watches/${id}/update`, w)

/** Человек снова разрешил сообщения — слежки, замершие после блокировки бота, оживают. */
export const unblockWatches = () => post('/watches/unblock')

/** Та же ли это слежка, что и поиск на экране: коллекция, модели и фоны совпадают. */
export function sameSearch(w, collection, models, backdrops) {
  const eq = (a, b) => a.length === b.length && [...a].sort().join('\u0001') === [...b].sort().join('\u0001')
  return w.collection === collection && eq(w.models, models) && eq(w.backdrops, backdrops)
}

/** Разрешение боту писать первым (Telegram спрашивает один раз). true — можно. */
export function askWriteAccess() {
  const tg = window.Telegram?.WebApp
  return new Promise(resolve => {
    try {
      if (!tg?.isVersionAtLeast?.('6.9')) return resolve(true)   // старый Telegram — не спросить
      tg.requestWriteAccess(ok => resolve(!!ok))
    } catch { resolve(true) }
  })
}

/** Подготовить экран Search к поиску слежки: коллекция откроется сама, с её моделями и фонами
 *  (api/savedSearch.js). Дальше — navigate('/search'). */
export function prepareWatchSearch(w) {
  // фильтры Search — свои у Sniper и TARGET (модель и фон цели); Black hunter — только его фоны;
  // у остальных инструментов — вся коллекция
  const tool = w.tool || 'sniper'
  const keep = tool === 'sniper' || tool === 'target'
  saveFilters(w.collection, keep ? w.models : [], keep || tool === 'black' ? w.backdrops : [])
  setLast(w.collection)
}

/** Тихие часы (14.12, шаг 10): { quiet_on, quiet_from, quiet_to, tz_min }. */
export const getPrefs = () => post('/prefs')
// tz — минут к UTC по часам телефона (Киев зимой +120)
export const setQuiet = (on, start, end) => post('/prefs/quiet', { on, start, end, tz: -new Date().getTimezoneOffset() })
