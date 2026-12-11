import { useState, useEffect, useRef, useMemo } from 'react'
import { getFilters, saveFilters, setLast } from '../../../api/savedSearch'
import { fetchListings } from '../../../api/listings'
import { trackVisit } from '../../../api/visit'
import { useRarity } from '../../../hooks/useRarity'
import { useModelSprite } from '../../../hooks/useModelSprite'
import ListingCard from './ListingCard'
import { useLiveList } from './useLiveList'
import ModelsSheet from './ModelsSheet'
import ModelRadar from './collection/ModelRadar'
import CollectionHeader from './collection/CollectionHeader'
import WatchBar from './collection/WatchBar'
import { LoadingTerminal, LoadError, EmptyList, Pager } from './collection/ListStates'

// Экран коллекции: данные, фильтры, живое сгорание и добор снизу.
// Вёрстка шапки, списков фильтров и состояний — в ./collection/ (В8).

const PAGE_SIZE = 15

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

// чёрные фоны: одна галочка у радара моделей выбирает оба (11.12.2026)
const BLACKS = ['Black', 'Onyx Black']

export default function CollectionListings({ col, onBack }) {
  const [items, setItems]                   = useState(null)
  const [total, setTotal]                   = useState(0)
  const [page, setPage]                     = useState(1)
  const [models, setModels]                 = useState([])
  const [backdrops, setBackdrops]           = useState([])
  // мультивыбор: массивы выбранных моделей/цветов; пустой массив = «все»
  // выбор помнится между запусками (api/savedSearch.js)
  const [modelFilter, setModelFilter]       = useState(() => getFilters(col.name).models)
  const [backdropFilter, setBackdropFilter] = useState(() => getFilters(col.name).backdrops)
  const [radarOpen, setRadarOpen]           = useState(false)   // радар моделей (кнопка Model)
  const [backdropOpen, setBackdropOpen]     = useState(false)
  // текст в строке поиска внутри списков; стирается при закрытии списка
  const [backdropQuery, setBackdropQuery]   = useState('')
  const [sheetModel, setSheetModel]         = useState(null)   // открыта шторка моделей (для этой модели)
  const scrollRef                           = useRef(null)
  const rarity = useRarity(col.name, models)

  // какой запрос списка завершился последним (ключ параметров) и с какой ошибкой.
  // «Идёт загрузка» = последний завершённый запрос не совпадает с текущими параметрами.
  const paramsKey = JSON.stringify([col.name, page, modelFilter, backdropFilter])
  const [done, setDone]                     = useState({ key: null, error: null })
  const [reloadTick, setReloadTick]         = useState(0)    // «Try again» → +1
  const loading = done.key !== paramsKey
  const error = loading ? null : done.error

  // живой список: опрос, пропажи, смена цен и переезды, добор снизу (useLiveList.js)
  const { fates, resetLive, checkOnEye, onFateDone, pointer } = useLiveList({
    col, page, pageSize: PAGE_SIZE, total, setTotal, items, setItems,
    modelFilter, backdropFilter, scrollRef, loading, error, paramsKey,
  })

  // счётчик: кто какую коллекцию открыл
  useEffect(() => { trackVisit('collection', col.name) }, [col.name])
  useEffect(() => { setLast(col.name) }, [col.name])
  useEffect(() => { saveFilters(col.name, modelFilter, backdropFilter) }, [col.name, modelFilter, backdropFilter])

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
        resetLive()
        if (data.models && data.models.length > 0) setModels(prev => prev.length > 0 ? prev : data.models.map(m => typeof m === 'string' ? { name: m, image: null } : m))
        if (data.backdrops && data.backdrops.length > 0) setBackdrops(prev => prev.length > 0 ? prev : data.backdrops)
        setDone({ key, error: null })
      })
      .catch(e => { if (alive) setDone({ key, error: e.message }) })
    scrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
    return () => { alive = false }
  }, [col.name, page, modelFilter, backdropFilter, reloadTick, resetLive])

  const retry = () => { setDone({ key: null, error: null }); setReloadTick(t => t + 1) }

  // открыть/закрыть радар моделей и список цветов (при закрытии списка стираем набранный в нём поиск)
  const openModel = open => setRadarOpen(open)
  const openColor = open => { setBackdropOpen(open); if (!open) setBackdropQuery('') }

  // радар: выбор применяется разом кнопкой внизу. black — галочка «Black + Onyx Black» у радара:
  // true — добавить оба чёрных фона к выбранным, false — убрать их, undefined — фоны не трогать
  function applyModels(list, black) {
    setModelFilter(list)
    if (black !== undefined) {
      setBackdropFilter(prev => {
        const rest = prev.filter(b => !BLACKS.includes(b))
        return black ? [...rest, ...blacks] : rest
      })
    }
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

  // чёрные фоны этой коллекции — для галочки у радара моделей
  const blacks = backdrops.filter(b => BLACKS.includes(b))

  // самый дешёвый лот в TON на экране — порог «дешевле, чем сейчас» в шторке «Следить»
  // (список отсортирован по цене; на 1-й странице первый TON-лот — самый дешёвый)
  const cheapestTon = page === 1 && !loading
    ? Number(items?.find(i => i.currency === 'TON')?.price_ton) || null : null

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
          colorActive={backdropFilter.some(b => !BLACKS.includes(b))}
          blacks={blacks}
          blackOn={blacks.length > 0 && blacks.every(b => backdropFilter.includes(b))}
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
        {...pointer}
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

      {/* «Следить» за этим поиском — кнопка внизу (collection/WatchBar.jsx) */}
      <WatchBar collection={col.name} models={modelFilter} backdrops={backdropFilter} cheapest={cheapestTon}
        hidden={!items || loading || !!error} />

      <style>{`
        @keyframes spin { to { transform: rotate(360deg) } }
      `}</style>
    </div>
  )
}
