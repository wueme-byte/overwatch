// «Живой список» экрана коллекции (04.12.2026: вынесено из CollectionListings.jsx без
// изменений логики). Пока список на экране:
//   • раз в LIVE_POLL_MS спрашиваем сервер про карточки на экране (/listings/live);
//   • пропавшие (сгорел/продан/снят) играют анимацию, место закрывается, снизу добирается лот;
//   • у кого сменилась цена — «хил»/«удар», потом переезд на место по цене (reorder.js),
//     переезды ждут, пока палец на экране;
//   • глазик — срочная проверка одного подарка;
//   • новый лот (этап 3, 15.12.2026; с 25.12 — любого маркета) — встаёт на своё место по цене и падает сверху
//     «трёхтонным блоком» (fate.playDrop); несколько — по очереди, раз в DROP_GAP_MS.
import { useState, useEffect, useLayoutEffect, useRef, useCallback } from 'react'
import { fetchListingsShared, checkLive } from '../../../api/listings'
import { MOVED } from './fate'
import { placeNew } from './reorder'
import { placeByPrice, nextLots, snapshot, flip, MoveQueue } from './reorder'
import { HEAL_MS, BAM_MS, priceColor } from './priceFx'
import { starsPrice } from '../../../lib/markets'
import { isAppActive } from '../../../lib/appActive'

// как часто спрашиваем сервер, не сгорели/не продались ли карточки на экране
const LIVE_POLL_MS = 3000   // 15.12: 6 → 3 с — лента Portals знает о продаже/цене за секунды; t.me не чаще (память «жив» 2 мин)
const LIVE_FIRST_MS = 3000
// сколько лотов брать сверх текущей страницы, чтобы найти следующие за последней карточкой
const AHEAD_EXTRA = 30
// добор после последней карточки (24.12): часть этих лотов может уже быть на экране, поэтому с запасом
const AFTER_SIZE = 20
// новые лоты падают по одному: несколько сразу — землетрясение вместо новости
const DROP_GAP_MS = 900

/**
 * list: { col, page, pageSize, total, setTotal, items, setItems, modelFilter, backdropFilter,
 *         scrollRef, loading, error, paramsKey } — состояние экрана, которое хук читает и меняет.
 * Возвращает: fates (адрес → анимация пропажи), resetLive() — при загрузке новой страницы,
 * checkOnEye, onFateDone (для карточек) и обработчики пальца/прокрутки для списка.
 */
export function useLiveList({ col, page, pageSize: PAGE_SIZE, total, setTotal, items, setItems,
                              modelFilter, backdropFilter, scrollRef, loading, error, paramsKey }) {
  // живой список: адрес → 'burned' | 'sold' | 'gone' | MOVED (карточка играет анимацию и пропадает)
  const [fates, setFates]   = useState({})
  const refillTimer         = useRef(null)
  // смена цены: перелёт после перерисовки и очередь переездов (сам переезд — moveOne)
  const flipRef             = useRef(null)
  const moveOneRef          = useRef(null)
  const [moves]             = useState(() => new MoveQueue())

  // свежие значения для таймеров и асинхронных ответов (обновляются после отрисовки)
  const fatesRef  = useRef(fates)
  const itemsRef  = useRef(items)
  const paramsRef = useRef(paramsKey)
  useEffect(() => { fatesRef.current = fates; itemsRef.current = items; paramsRef.current = paramsKey })

  // новые лоты: очередь падений и время прошлого ответа сервера (с него спрашиваем новые)
  const dropQueue = useRef([])
  const dropTimer = useRef(null)
  const sinceRef  = useRef(0)
  const dropOneRef = useRef(null)

  // новая страница/фильтр — прошлые анимации, переезды и падения не нужны
  const resetLive = useCallback(() => {
    setFates({}); moves.clear()
    dropQueue.current = []; clearTimeout(dropTimer.current); dropTimer.current = null
  }, [moves])

  // в очередь падений — по одному раз в DROP_GAP_MS
  const queueDrops = useCallback(lots => {
    const known = new Set([...(itemsRef.current || []).map(x => x.name), ...dropQueue.current.map(x => x.name)])
    for (const lot of lots) if (!known.has(lot.name)) { dropQueue.current.push(lot); known.add(lot.name) }
    if (dropTimer.current || !dropQueue.current.length) return
    const next = () => {
      const lot = dropQueue.current.shift()
      if (!lot) { dropTimer.current = null; return }
      dropOneRef.current?.(lot)
      dropTimer.current = setTimeout(next, DROP_GAP_MS)
    }
    next()
  }, [])

  // Ответ живого опроса: пропавшие играют свою анимацию (fates), у кого сменилась цена —
  // новая цена, «хил»/«удар» на карточке (ListingCard) и переезд на новое место в очереди.
  const applyLive = useCallback(({ status, prices, new: fresh, now }) => {
    if (now) sinceRef.current = now
    if (fresh?.length) queueDrops(fresh)
    if (Object.keys(status).length) setFates(f => ({ ...f, ...status }))
    const changed = {}
    for (const x of itemsRef.current || []) {
      const np = prices[x.nft_address]
      if (np == null || status[x.nft_address] || fatesRef.current[x.nft_address] || starsPrice(x)) continue      // цена в звёздах — смену цены в TON не показываем
      const was = Number(x.price_ton), next = Number(np)
      if (was === next) continue
      const dir = next < was ? 'down' : 'up'
      // key — новая цена: две смены подряд на одну и ту же цену не бывает
      changed[x.nft_address] = { price_ton: np, _price: { dir, from: x.price_ton, diff: Math.abs(next - was).toFixed(2), key: np, at: Date.now() } }
      moves.add(x.nft_address, dir === 'down' ? HEAL_MS : BAM_MS, addr => moveOneRef.current?.(addr))
    }
    if (Object.keys(changed).length) {
      setItems(list => list && list.map(x => (changed[x.nft_address] ? { ...x, ...changed[x.nft_address] } : x)))
    }
  }, [moves, setItems, queueDrops])

  // Живой список: раз в LIVE_POLL_MS спрашиваем сервер про карточки на экране.
  // Сгоревшие/проданные играют анимацию, место схлопывается, снизу добирается следующий лот.
  useEffect(() => {
    if (loading || error) return
    let alive = true, timer
    const poll = async () => {
      if (!alive) return
      const shown = (itemsRef.current || []).filter(x => x.nft_address && !fatesRef.current[x.nft_address])
      if (isAppActive() && shown.length) {          // свёрнуто или скрыто — пропускаем ход
        try {
          const news = await checkLive(col.name, shown, [],
            { models: modelFilter, backdrops: backdropFilter, since: sinceRef.current })
          if (alive) applyLive(news)
        } catch { /* сеть моргнула — спросим в следующий раз */ }
      }
      if (alive) timer = setTimeout(poll, LIVE_POLL_MS)
    }
    timer = setTimeout(poll, LIVE_FIRST_MS)
    return () => { alive = false; clearTimeout(timer) }
  }, [paramsKey, loading, error, col.name, applyLive, modelFilter, backdropFilter])

  useEffect(() => () => clearTimeout(refillTimer.current), [])

  // Глазик: Telegram открывает подарок поверх приложения, а у сгоревшего — окно «сгорел».
  // Сразу просим сервер проверить именно этот подарок и показываем ответ без пауз
  // (04.12.2026: пауза 1.5 с ощущалась как лаг).
  // Фильтры экрана — те же, что у живого опроса: без них сервер отдаёт новые лоты всей
  // коллекции, и после глазика на экран падали лоты мимо фильтров (17.12.2026).
  // Ответ пришёл, когда фильтр уже сменили, — новые лоты из него не берём.
  const checkOnEye = useCallback(item => {
    if (!item.nft_address) return
    const key = paramsRef.current
    checkLive(col.name, [item], [item.nft_address],
      { models: modelFilter, backdrops: backdropFilter, since: sinceRef.current })
      .then(news => applyLive(paramsRef.current === key ? news : { ...news, new: [] }))
      .catch(() => {})
  }, [col.name, applyLive, modelFilter, backdropFilter])

  // Выдача с начала и до конца текущей страницы (+ запас): по ней видно, какой лот идёт
  // следом за последней карточкой на экране (добор снизу, переезд после смены цены).
  const aheadParams = () => ({ collection: col.name, page: 1, pageSize: Math.min(500, page * PAGE_SIZE + AHEAD_EXTRA), model: modelFilter, backdrop: backdropFilter })

  // Лоты, из которых берём следующие `count` после живых карточек list: { pool, total, start }.
  // Обычно хватает короткого ответа «после последней карточки». Её уже нет на сервере или цены там
  // старее экрана и лотов не набралось — берём выдачу целиком, как раньше.
  async function lotsAhead(list, isLiving, count) {
    const last = list.filter(isLiving).at(-1)
    if (last?.nft_address) {
      const data = await fetchListingsShared({ collection: col.name, pageSize: AFTER_SIZE, after: last.nft_address, model: modelFilter, backdrop: backdropFilter })
      const whole = data.rest != null && data.rest <= data.items.length      // дальше лотов нет
      if (data.rest != null && (whole || nextLots(data.items, list, isLiving, count).length >= count)) {
        return { pool: data.items, total: data.total, start: 0 }
      }
    }
    const data = await fetchListingsShared(aheadParams())
    return { pool: data.items, total: data.total, start: (page - 1) * PAGE_SIZE }
  }

  async function moveOne(addr) {
    const key = paramsRef.current
    const isLiving = x => !fatesRef.current[x.nft_address]
    let list = itemsRef.current || []
    const card = list.find(x => x.nft_address === addr)
    if (!card || !isLiving(card)) return
    // подорожал дороже последней карточки, а дальше есть ещё лоты — узнаём цену следующего:
    // дешевле нашей — значит, нам место уже на другой странице
    let nextPrice = null
    const last = list.filter(x => x !== card && isLiving(x)).at(-1)
    if (last && Number(card.price_ton) > Number(last.price_ton) && page * PAGE_SIZE < total) {
      const other = x => isLiving(x) && x.nft_address !== addr
      const { pool } = await lotsAhead(list.filter(x => x !== card), other, 1)
      if (key !== paramsRef.current) return
      list = itemsRef.current || []
      // следующий лот — по цене после последней карточки, кроме самой переезжающей
      const [nxt] = nextLots(pool, list.filter(x => x !== card), other, 1)
      nextPrice = nxt ? Number(nxt.price_ton) : null
    }
    const res = placeByPrice(list, addr, isLiving, { hasPrev: page > 1, nextPrice })
    if (res.leave) { setFates(f => ({ ...f, [addr]: MOVED })); return }
    if (res.items === list) return
    flipRef.current = { before: snapshot(scrollRef.current), opts: { lifted: addr, color: priceColor(card._price?.dir) } }
    setItems(res.items)
  }

  useEffect(() => { moveOneRef.current = moveOne })

  // Новый лот Portals: место по цене среди живых карточек (reorder.placeNew). Дешевле начала не
  // первой страницы или дороже конца полной — не наша страница, пропускаем. Встал на полную
  // страницу — последняя карточка уезжает вниз (MOVED), её место теперь на следующей.
  function dropOne(lot) {
    const list = itemsRef.current || []
    const isLiving = x => !fatesRef.current[x.nft_address]
    const res = placeNew(list, lot, isLiving, { hasPrev: page > 1, hasNext: page * PAGE_SIZE < total, pageSize: PAGE_SIZE })
    if (!res) return
    const card = { ...lot, _drop: { at: Date.now(), lag: lot.lag } }
    flipRef.current = { before: snapshot(scrollRef.current), opts: { quick: true } }
    setItems(cur => {
      const c = cur || []
      const i = res.before ? c.findIndex(x => x.nft_address === res.before) : c.length
      return [...c.slice(0, i < 0 ? c.length : i), card, ...c.slice(i < 0 ? c.length : i)]
    })
    setTotal(t => (t || 0) + 1)
    if (res.pushOut) setFates(f => ({ ...f, [res.pushOut]: MOVED }))
  }
  useEffect(() => { dropOneRef.current = dropOne })

  useEffect(() => () => clearTimeout(dropTimer.current), [])

  // новый порядок уже в DOM — ведём карточки со старых мест на новые
  useLayoutEffect(() => {
    const f = flipRef.current
    if (!f) return
    flipRef.current = null
    flip(scrollRef.current, f.before, f.opts)
  }, [items, scrollRef])

  useEffect(() => () => moves.clear(), [moves])

  // карточка доиграла анимацию — убираем её (остальные подъезжают сдвигом, flip) и добираем список с сервера
  const handleFateDone = addr => {
    flipRef.current = { before: snapshot(scrollRef.current), opts: { quick: true } }
    setItems(list => list ? list.filter(x => x.nft_address !== addr) : list)
    // карточки больше нет — и запись о ней не нужна: иначе fates рос бы весь просмотр страницы
    // (каждый сгоревший/проданный лот навсегда; perf-аудит 10.12)
    setFates(f => {
      if (!(addr in f)) return f
      const rest = { ...f }
      delete rest[addr]
      return rest
    })
    clearTimeout(refillTimer.current)
    refillTimer.current = setTimeout(() => {
      const key = paramsRef.current
      const isLiving = x => !fatesRef.current[x.nft_address]
      const now = itemsRef.current || []
      lotsAhead(now, isLiving, PAGE_SIZE - now.filter(isLiving).length)
        .then(data => {
          if (key !== paramsRef.current) return   // пользователь уже ушёл на другую страницу/фильтр
          setItems(cur => {
            // карточки на экране остаются на своих местах (и те, что ещё доигрывают анимацию)
            const kept = cur || []
            const room = PAGE_SIZE - kept.filter(isLiving).length
            if (room <= 0) return kept
            const add = nextLots(data.pool, kept, isLiving, room, data.start)
            // _entering: карточка добралась снизу — при появлении сыграет «въезд»
            return [...kept, ...add.map(x => ({ ...x, _entering: true }))]
          })
          setTotal(data.total)
        })
        .catch(() => {})
    }, 300)
  }

  // одна и та же функция для всех карточек (ListingCard в memo); свежий handleFateDone — через ref
  const fateDoneRef = useRef(null)
  useEffect(() => { fateDoneRef.current = handleFateDone })
  const onFateDone = useCallback(addr => fateDoneRef.current?.(addr), [])

  const pointer = {
    onPointerDown: () => moves.touchStart(),
    onPointerUp: () => moves.touchEnd(),
    onPointerCancel: () => moves.touchEnd(),
    onScroll: () => moves.scrolled(),
  }
  return { fates, resetLive, checkOnEye, onFateDone, pointer }
}
