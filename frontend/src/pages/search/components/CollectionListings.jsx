import { useState, useEffect, useRef } from 'react'
import { fetchListings, checkLive } from '../../../api/listings'
import { trackVisit } from '../../../api/visit'
import { useRarity } from '../../../hooks/useRarity'
import { useModelSprite } from '../../../hooks/useModelSprite'
import ListingCard from './ListingCard'
import ModelsSheet from './ModelsSheet'
import ModelRadar from './collection/ModelRadar'
import CollectionHeader from './collection/CollectionHeader'
import { LoadingTerminal, LoadError, EmptyList, Pager } from './collection/ListStates'

// Экран коллекции: данные, фильтры, живое сгорание и добор снизу.
// Вёрстка шапки, списков фильтров и состояний — в ./collection/ (В8).

const PAGE_SIZE = 15
// как часто спрашиваем сервер, не сгорели/не продались ли карточки на экране
const EYE_FATE_DELAY_MS = 1500   // после глазика: окно Telegram успевают закрыть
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
  const modelImageUrl = name => col.address && name
    ? `https://ddejfvww7sqtk.cloudfront.net/images/attrs/${col.address}/${btoa(unescape(encodeURIComponent(name)))}.webp`
    : null
  const giftBase = (items?.[0]?.name || '').split(' #')[0]
  const modelImageFallback = name => giftBase && name
    ? `https://cdn.changes.tg/gifts/models/${encodeURIComponent(giftBase)}/png/${encodeURIComponent(name)}.png`
    : null
  const modelImageSources = name => [modelImageUrl(name), modelImageFallback(name)].filter(Boolean)
  // общая картинка всех моделей (одна на коллекцию); пока её нет — иконки по одной (ModelIcon)
  const sprite = useModelSprite(col.name)
  const modelIcons = { sprite, sources: modelImageSources }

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
        if (data.models && data.models.length > 0) setModels(prev => prev.length > 0 ? prev : data.models.map(m => typeof m === 'string' ? { name: m, image: null } : m))
        if (data.backdrops && data.backdrops.length > 0) setBackdrops(prev => prev.length > 0 ? prev : data.backdrops)
        setDone({ key, error: null })
      })
      .catch(e => { if (alive) setDone({ key, error: e.message }) })
    scrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
    return () => { alive = false }
  }, [col.name, page, modelFilter, backdropFilter, reloadTick])

  const retry = () => { setDone({ key: null, error: null }); setReloadTick(t => t + 1) }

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
          const st = await checkLive(col.name, shown)
          if (alive && Object.keys(st).length) setFates(f => ({ ...f, ...st }))
        } catch { /* сеть моргнула — спросим в следующий раз */ }
      }
      if (alive) timer = setTimeout(poll, LIVE_POLL_MS)
    }
    timer = setTimeout(poll, LIVE_FIRST_MS)
    return () => { alive = false; clearTimeout(timer) }
  }, [paramsKey, loading, error, col.name])

  useEffect(() => () => clearTimeout(refillTimer.current), [])

  // Глазик: Telegram открывает подарок поверх приложения, а у сгоревшего — окно «сгорел».
  // Сразу просим сервер проверить именно этот подарок; анимацию запускаем чуть позже,
  // чтобы она не прошла под окном Telegram, пока человек его закрывает.
  const eyeTimer = useRef(0)
  const checkOnEye = item => {
    if (!item.nft_address) return
    checkLive(col.name, [item], [item.nft_address])
      .then(st => {
        if (!Object.keys(st).length) return
        clearTimeout(eyeTimer.current)
        eyeTimer.current = setTimeout(() => setFates(f => ({ ...f, ...st })), EYE_FATE_DELAY_MS)
      })
      .catch(() => {})
  }
  useEffect(() => () => clearTimeout(eyeTimer.current), [])

  // карточка доиграла анимацию и схлопнулась — убираем её и добираем список с сервера
  const handleFateDone = addr => {
    setItems(list => list ? list.filter(x => x.nft_address !== addr) : list)
    clearTimeout(refillTimer.current)
    refillTimer.current = setTimeout(() => {
      const key = paramsRef.current
      // Берём выдачу с начала и до конца текущей страницы (+ запас), чтобы найти,
      // какой лот идёт следом за последней карточкой на экране.
      const size = Math.min(500, page * PAGE_SIZE + 10)
      fetchListings({ collection: col.name, page: 1, pageSize: size, model: modelFilter, backdrop: backdropFilter })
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
                  onFateDone={() => handleFateDone(item.nft_address)}
                />
              ))
            )}

            {totalPages > 1 && <Pager page={page} totalPages={totalPages} setPage={setPage} />}
          </>
        )}
      </div>

      <style>{`
        @keyframes spin { to { transform: rotate(360deg) } }
      `}</style>
    </div>
  )
}
