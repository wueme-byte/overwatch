import { useState, useEffect, useLayoutEffect, useRef, useCallback, useMemo } from 'react'
import { fetchListings, fetchListingsShared, checkLive } from '../../../api/listings'
import { trackVisit } from '../../../api/visit'
import { useRarity } from '../../../hooks/useRarity'
import { useModelSprite } from '../../../hooks/useModelSprite'
import ListingCard from './ListingCard'
import { placeByPrice, snapshot, flip, MoveQueue } from './reorder'
import { HEAL_MS, BAM_MS, priceColor } from './priceFx'
import ModelsSheet from './ModelsSheet'
import ModelRadar from './collection/ModelRadar'
import CollectionHeader from './collection/CollectionHeader'
import { LoadingTerminal, LoadError, EmptyList, Pager } from './collection/ListStates'

// Экран коллекции: данные, фильтры, живое сгорание и добор снизу.
// Вёрстка шапки, списков фильтров и состояний — в ./collection/ (В8).

const PAGE_SIZE = 15
// как часто спрашиваем сервер, не сгорели/не продались ли карточки на экране
const LIVE_POLL_MS = 6000   // сервер отвечает за миллисекунды, а сгорание/продажа видны раньше
const LIVE_FIRST_MS = 3000

const BG = (
  <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', overflow: 'hidden', zIndex: 0 }}>
    <div style={{
      position: 'absolute', top: '-10%', left: '-10%',
      width: 320, height: 320, borderRadius: '50%',
      background: 'radial-gradient(circle, rgba(109,40,217,0.18) 0%, transparent 70%)',
    }}/>
    <div style={{
      position: 'absolute', bottom: '5%', right: '-15%',
      width: 280, height: 280, borderRadius: '50%',
      background: 'radial-gradient(circle, rgba(3,105,161,0.14) 0%, transparent 70%)',
    }}/>
    <div style={{
      position: 'absolute', inset: 0,
      backgroundImage: 'radial-gradient(rgba(255,255,255,0.025) 1px, transparent 1px)',
      backgroundSize: '20px 20px',
    }}/>
  </div>
)

// лот маркета Telegram за звёзды: на карточке цена в звёздах, смену цены в TON не показываем
const paysInStars = x => x.marketplace === 'Telegram' && !x.attributes?.tg_ton_only && x.attributes?.tg_stars

const toggle = (arr, v) => arr.includes(v) ? arr.filter(x => x !== v) : [...arr, v]

export default function CollectionListings({ col, onBack }) {
  const [items, setItems]                   = useState(null)
  const [total, setTotal]                   = useState(0)
  const [page, setPage]                     = useState(1)
  const [models, setModels]                 = useState([])
  const [backdrops, setBackdrops]           = useState([])
  // мультивыбор: массивы выбранных моделей/цветов; пустой массив = «все»
  const [modelFilter, setModelFilter]       = useState([])
  const [backdropFilter, setBackdropFilter] = useState([])
  const [radarOpen, setRadarOpen]           = useState(false)   // радар моделей (кнопка Model)
  const [backdropOpen, setBackdropOpen]     = useState(false)
  // текст в строке поиска внутри списков; стирается при закрытии списка
  const [backdropQuery, setBackdropQuery]   = useState('')
  const [sheetModel, setSheetModel]         = useState(null)   // открыта шторка моделей (для этой модели)
  // живой список: адрес → 'burned' | 'sold' | 'gone' (карточка играет анимацию и пропадает)
  const [fates, setFates]                   = useState({})
  const scrollRef                           = useRef(null)
  const refillTimer                         = useRef(null)
  // смена цены: перелёт после перерисовки и очередь переездов (сам переезд — moveOne)
  const flipRef                             = useRef(null)
  const moveOneRef                          = useRef(null)
  const [moves]                             = useState(() => new MoveQueue())
  const rarity = useRarity(col.name, models)

  // какой запрос списка завершился последним (ключ параметров) и с какой ошибкой.
  // «Идёт загрузка» = последний завершённый запрос не совпадает с текущими параметрами.
  const paramsKey = JSON.stringify([col.name, page, modelFilter, backdropFilter])
  const [done, setDone]                     = useState({ key: null, error: null })
  const [reloadTick, setReloadTick]         = useState(0)    // «Try again» → +1
  const loading = done.key !== paramsKey
  const error = loading ? null : done.error

  // свежие значения для таймеров и асинхронных ответов (обновляются после отрисовки)
  const fatesRef  = useRef(fates)
  const itemsRef  = useRef(items)
  const paramsRef = useRef(paramsKey)
  useEffect(() => { fatesRef.current = fates; itemsRef.current = items; paramsRef.current = paramsKey })

  // счётчик: кто какую коллекцию открыл
  useEffect(() => { trackVisit('collection', col.name) }, [col.name])

  const totalPages = Math.ceil(total / PAGE_SIZE)

  // иконка модели без фона (та же, что в фильтре по модели)
  // Источники по порядку: иконка GetGems; если её нет (у новых крафтовых моделей
  // GetGems отдаёт 403) — картинка модели с cdn.changes.tg. Там папка названа по
  // имени подарка в единственном числе ("Myth Mask"), берём его из имени лота.
  const giftBase = (items?.[0]?.name || '').split(' #')[0]
  // общая картинка всех моделей (одна на коллекцию); пока её нет — иконки по одной (ModelIcon)
  const sprite = useModelSprite(col.name)
  // один и тот же объект, пока не сменились картинки, — иначе каждая карточка
  // перерисовывалась бы на любое изменение списка (ListingCard в memo)
  const modelIcons = useMemo(() => {
    const modelImageUrl = name => col.address && name
      ? `https://ddejfvww7sqtk.cloudfront.net/images/attrs/${col.address}/${btoa(unescape(encodeURIComponent(name)))}.webp`
      : null
    const modelImageFallback = name => giftBase && name
      ? `https://cdn.changes.tg/gifts/models/${encodeURIComponent(giftBase)}/png/${encodeURIComponent(name)}.png`
      : null
    return { sprite, sources: name => [modelImageUrl(name), modelImageFallback(name)].filter(Boolean) }
  }, [sprite, col.address, giftBase])

  // загрузка страницы списка при смене коллекции / страницы / фильтров / «Try again»
  useEffect(() => {
    let alive = true
    const key = JSON.stringify([col.name, page, modelFilter, backdropFilter])
    fetchListings({ collection: col.name, page, pageSize: PAGE_SIZE, model: modelFilter, backdrop: backdropFilter })
      .then(data => {
        if (!alive) return
        setItems(data.items)
        setTotal(data.total)
        setFates({})
        moves.clear()
        if (data.models && data.models.length > 0) setModels(prev => prev.length > 0 ? prev : data.models.map(m => typeof m === 'string' ? { name: m, image: null } : m))
        if (data.backdrops && data.backdrops.length > 0) setBackdrops(prev => prev.length > 0 ? prev : data.backdrops)
        setDone({ key, error: null })
      })
      .catch(e => { if (alive) setDone({ key, error: e.message }) })
    scrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
    return () => { alive = false }
  }, [col.name, page, modelFilter, backdropFilter, reloadTick, moves])

  const retry = () => { setDone({ key: null, error: null }); setReloadTick(t => t + 1) }

  // Ответ живого опроса: пропавшие играют свою анимацию (fates), у кого сменилась цена —
  // новая цена, «хил»/«удар» на карточке (ListingCard) и переезд на новое место в очереди.
  const applyLive = useCallback(({ status, prices }) => {
    if (Object.keys(status).length) setFates(f => ({ ...f, ...status }))
    const changed = {}
    for (const x of itemsRef.current || []) {
      const np = prices[x.nft_address]
      if (np == null || status[x.nft_address] || fatesRef.current[x.nft_address] || paysInStars(x)) continue
      const was = Number(x.price_ton), next = Number(np)
      if (was === next) continue
      const dir = next < was ? 'down' : 'up'
      // key — новая цена: две смены подряд на одну и ту же цену не бывает
      changed[x.nft_address] = { price_ton: np, _price: { dir, from: x.price_ton, diff: Math.abs(next - was).toFixed(2), key: np } }
      moves.add(x.nft_address, dir === 'down' ? HEAL_MS : BAM_MS, addr => moveOneRef.current?.(addr))
    }
    if (Object.keys(changed).length) {
      setItems(list => list && list.map(x => (changed[x.nft_address] ? { ...x, ...changed[x.nft_address] } : x)))
    }
  }, [moves])

  // Живой список: раз в LIVE_POLL_MS спрашиваем сервер про карточки на экране.
  // Сгоревшие/проданные играют анимацию, место схлопывается, снизу добирается следующий лот.
  useEffect(() => {
    if (loading || error) return
    let alive = true, timer
    const poll = async () => {
      if (!alive) return
      const shown = (itemsRef.current || []).filter(x => x.nft_address && !fatesRef.current[x.nft_address])
      if (!document.hidden && shown.length) {
        try {
          const news = await checkLive(col.name, shown)
          if (alive) applyLive(news)
        } catch { /* сеть моргнула — спросим в следующий раз */ }
      }
      if (alive) timer = setTimeout(poll, LIVE_POLL_MS)
    }
    timer = setTimeout(poll, LIVE_FIRST_MS)
    return () => { alive = false; clearTimeout(timer) }
  }, [paramsKey, loading, error, col.name, applyLive])

  useEffect(() => () => clearTimeout(refillTimer.current), [])

  // Глазик: Telegram открывает подарок поверх приложения, а у сгоревшего — окно «сгорел».
  // Сразу просим сервер проверить именно этот подарок и показываем ответ без пауз
  // (04.12.2026: пауза 1.5 с ощущалась как лаг).
  const checkOnEye = useCallback(item => {
    if (!item.nft_address) return
    checkLive(col.name, [item], [item.nft_address])
      .then(applyLive)
      .catch(() => {})
  }, [col.name, applyLive])

  // Выдача с начала и до конца текущей страницы (+ запас): по ней видно, какой лот идёт
  // следом за последней карточкой на экране (добор снизу, переезд после смены цены).
  const aheadParams = () => ({ collection: col.name, page: 1, pageSize: Math.min(500, page * PAGE_SIZE + 10), model: modelFilter, backdrop: backdropFilter })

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
      const data = await fetchListingsShared(aheadParams())
      if (key !== paramsRef.current) return
      const shown = new Set((itemsRef.current || []).map(x => x.nft_address))
      const from = data.items.findIndex(x => x.nft_address === last.nft_address) + 1
      const nxt = from > 0 ? data.items.slice(from).find(x => !shown.has(x.nft_address) && !fatesRef.current[x.nft_address]) : null
      nextPrice = nxt ? Number(nxt.price_ton) : null
      list = itemsRef.current || []
    }
    const res = placeByPrice(list, addr, isLiving, { hasPrev: page > 1, nextPrice })
    if (res.leave) { setFates(f => ({ ...f, [addr]: 'moved' })); return }
    if (res.items === list) return
    flipRef.current = { before: snapshot(scrollRef.current), opts: { lifted: addr, color: priceColor(card._price?.dir) } }
    setItems(res.items)
  }

  useEffect(() => { moveOneRef.current = moveOne })

  // новый порядок уже в DOM — ведём карточки со старых мест на новые
  useLayoutEffect(() => {
    const f = flipRef.current
    if (!f) return
    flipRef.current = null
    flip(scrollRef.current, f.before, f.opts)
  }, [items])

  useEffect(() => () => moves.clear(), [moves])

  // карточка доиграла анимацию — убираем её (остальные подъезжают сдвигом, flip) и добираем список с сервера
  const handleFateDone = addr => {
    flipRef.current = { before: snapshot(scrollRef.current), opts: { quick: true } }
    setItems(list => list ? list.filter(x => x.nft_address !== addr) : list)
    clearTimeout(refillTimer.current)
    refillTimer.current = setTimeout(() => {
      const key = paramsRef.current
      fetchListingsShared(aheadParams())
        .then(data => {
          if (key !== paramsRef.current) return   // пользователь уже ушёл на другую страницу/фильтр
          setItems(cur => {
            // карточки на экране остаются на своих местах (и те, что ещё доигрывают анимацию)
            const kept = cur || []
            const shown = new Set(kept.map(x => x.nft_address))
            const living = kept.filter(x => !fatesRef.current[x.nft_address])
            const room = PAGE_SIZE - living.length
            if (room <= 0) return kept
            // следующие — те, что в выдаче стоят после последней живой карточки.
            // Новые дешёвые лоты наверх посреди просмотра не вставляем.
            const lastAddr = living.length ? living[living.length - 1].nft_address : null
            const from = lastAddr ? data.items.findIndex(x => x.nft_address === lastAddr) + 1 : 0
            const pool = from > 0 ? data.items.slice(from) : data.items.slice(Math.max(0, (page - 1) * PAGE_SIZE))
            const add = pool.filter(x => !shown.has(x.nft_address) && !fatesRef.current[x.nft_address]).slice(0, room)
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

  // открыть/закрыть радар моделей и список цветов (при закрытии списка стираем набранный в нём поиск)
  const openModel = open => setRadarOpen(open)
  const openColor = open => { setBackdropOpen(open); if (!open) setBackdropQuery('') }

  // радар: выбор применяется разом кнопкой внизу
  function applyModels(list) {
    setModelFilter(list)
    setPage(1)
    openModel(false)
  }

  // цвет: null — сбросить («All colors») и закрыть список; значение — добавить/убрать.
  // Первый выбор (когда ещё ничего не выбрано) закрывает список — обычно ищут один
  // цвет. Если уже что-то выбрано — список остаётся открытым, чтобы набрать несколько
  function handleBackdropFilter(b) {
    const first = backdropFilter.length === 0
    setBackdropFilter(prev => b === null ? [] : toggle(prev, b))
    setPage(1)
    if (b === null || first) openColor(false)
  }

  // кнопка ✕ в шапке: сбросить и модели, и цвета разом
  function resetFilters() {
    setModelFilter([])
    setBackdropFilter([])
    setPage(1)
    openModel(false)
    openColor(false)
  }

  return (
    <div style={{ background: '#080808', height: '100svh', display: 'flex', flexDirection: 'column', position: 'relative', overflow: 'hidden' }}>
      {BG}

      {radarOpen && (
        <ModelRadar
          title={col.name}
          models={models}
          rarity={rarity}
          selected={modelFilter}
          icons={modelIcons}
          colorActive={backdropFilter.length > 0}
          onApply={applyModels}
          onClose={() => openModel(false)}
        />
      )}

      {sheetModel && (
        <ModelsSheet
          title={col.name}
          rarity={rarity}
          available={models.map(m => m.name)}
          selected={sheetModel}
          icons={modelIcons}
          onPick={m => { setModelFilter([m]); setPage(1); setSheetModel(null) }}
          onClose={() => setSheetModel(null)}
        />
      )}

      <CollectionHeader
        col={col} total={total} onBack={onBack}
        models={models} backdrops={backdrops}
        modelFilter={modelFilter} backdropFilter={backdropFilter}
        handleBackdropFilter={handleBackdropFilter} resetFilters={resetFilters}
        radarOpen={radarOpen} backdropOpen={backdropOpen} openModel={openModel} openColor={openColor}
        backdropQuery={backdropQuery} setBackdropQuery={setBackdropQuery}
      />

      {/* Тап мимо открытого списка фильтра (по лотам ниже шапки) закрывает его и не открывает
          карточку под ним. Подложка внутри шапки этого не умеет: из-за backdropFilter шапки её
          position: fixed накрывает только саму шапку. Эта — поверх списка (zIndex 10),
          но под шапкой со списками (zIndex 20). */}
      {backdropOpen && (
        <div
          onClick={() => { openModel(false); openColor(false) }}
          style={{ position: 'fixed', inset: 0, zIndex: 15 }}
        />
      )}

      {/* ── список ── */}
      <div
        ref={scrollRef}
        // палец на экране / прокрутка — переезды карточек ждут (MoveQueue)
        onPointerDown={() => moves.touchStart()}
        onPointerUp={() => moves.touchEnd()}
        onPointerCancel={() => moves.touchEnd()}
        onScroll={() => moves.scrolled()}
        style={{ flex: 1, overflowY: 'auto', padding: '12px 16px 32px', position: 'relative', zIndex: 10, display: 'flex', flexDirection: 'column', gap: 8 }}
      >
        {loading && <LoadingTerminal />}

        {error && <LoadError onRetry={retry} />}

        {items && !loading && (
          <>
            {items.length === 0 ? <EmptyList /> : (
              items.map((item, i) => (
                <ListingCard
                  key={item.nft_address || `${item.name}-${i}`}
                  item={item}
                  isBest={i === 0 && page === 1}
                  rarity={item.model ? rarity[item.model] : undefined}
                  modelIcons={modelIcons}
                  onRarityClick={setSheetModel}
                  onEye={checkOnEye}
                  fate={item.nft_address ? fates[item.nft_address] : undefined}
                  entering={!!item._entering}
                  onFateDone={onFateDone}
                />
              ))
            )}

            {totalPages > 1 && <div data-flip="pager"><Pager page={page} totalPages={totalPages} setPage={setPage} /></div>}
          </>
        )}
      </div>

      <style>{`
        @keyframes spin { to { transform: rotate(360deg) } }
      `}</style>
    </div>
  )
}
