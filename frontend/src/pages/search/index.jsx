import { useState, useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { fetchCollections, fetchTrends } from '../../api/collections'
import { getLast, setLast } from '../../api/savedSearch'
import AnimatedSearch from './components/AnimatedSearch'
import CollectionCard from './components/CollectionCard'
import CollectionListings from './components/CollectionListings'

const BG = (
  <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', overflow: 'hidden', zIndex: 0 }}>
    <div className="orb-a" style={{
      position: 'absolute', top: '-10%', left: '-10%',
      width: 320, height: 320, borderRadius: '50%',
      background: 'radial-gradient(circle, rgba(109,40,217,0.18) 0%, transparent 70%)',
    }}/>
    <div className="orb-b" style={{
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

// Новинки: поднимаются в начало списка и получают плашку NEW.
// Какие коллекции новые и в каком порядке, решает сервер (warm.py → поля is_new, new_rank).
const isNewCollection = col => col.is_new === true

// Закреплённые сразу после новинок — без плашки NEW, порядок в массиве = порядок на экране
const PINNED_COLLECTIONS = ['plush pepe']

// Порядок: новинки → закреплённые → остальные как пришли → Toy Bears в конце
const NEW_SLOTS = 100   // с запасом: новинок всегда меньше
const collectionRank = col => {
  const name = col.name.toLowerCase()
  const top = NEW_SLOTS + PINNED_COLLECTIONS.length
  if (isNewCollection(col)) return (col.new_rank ?? 0) - top
  const j = PINNED_COLLECTIONS.findIndex(n => name.includes(n))
  if (j !== -1) return NEW_SLOTS + j - top
  return name.includes('toy bear') ? 1 : 0
}

// П4: загрузка списка коллекций. Пустой ответ или сбой — это ошибка загрузки,
// а не «ничего не найдено» (раньше показывалось «Nothing found» без кнопки повтора)
function loadCollections(setCollections, setColsError, setLoadingCols) {
  fetchCollections()
    .then(list => { setCollections(list); setColsError(!list?.length) })
    .catch(() => setColsError(true))
    .finally(() => setLoadingCols(false))
}

export default function Search() {
  const navigate = useNavigate()
  const location = useLocation()

  const [exiting, setExiting]         = useState(false)
  const [collections, setCollections] = useState([])
  const [trends, setTrends]           = useState({})      // недельные линии флора: {имя: [...]}
  const [searchOpen, setSearchOpen]   = useState(false)
  const [loadingCols, setLoadingCols] = useState(true)
  const [colsError, setColsError]     = useState(false)
  const [filter, setFilter]           = useState('')
  const [selected, setSelected]       = useState(null)
  // закрыли Overwatch внутри коллекции — при следующем заходе она открывается сама,
  // с теми же моделями и фонами (api/savedSearch.js)
  const [lastName, setLastName]       = useState(getLast)

  useEffect(() => { loadCollections(setCollections, setColsError, setLoadingCols) }, [])

  // линии флора за неделю — отдельным лёгким запросом, не задерживают список коллекций
  useEffect(() => {
    let alive = true
    fetchTrends().then(t => alive && setTrends(t))
    return () => { alive = false }
  }, [])
  const retryCollections = () => {
    setLoadingCols(true)
    setColsError(false)
    loadCollections(setCollections, setColsError, setLoadingCols)
  }

  const filtered = collections
    .filter(c => c.name.toLowerCase().includes(filter.toLowerCase().trim()))
    .sort((a, b) => collectionRank(a) - collectionRank(b))

  // пришли из Equipment ради инструмента (14.12): TARGET — в коллекции сразу подсказка «зажми лот»
  const fromTool = location.state?.tool
  // пришли по кнопке «Открыть в Overwatch» из сообщения о лоте (StartParam, 14.12): временный
  // просмотр его коллекции с моделью лота — сохранённый поиск человека не трогаем
  const link = location.state?.focusCol ? location.state : null
  const linked = !selected && link ? collections.find(c => c.name === link.focusCol) : null
  const open = selected || linked || (lastName && collections.find(c => c.name === lastName))
  if (open) {
    // key: другая коллекция — новый экран (фильтры — сохранённые для неё, страница — первая)
    return <CollectionListings key={open.name} col={open} targetIntro={fromTool === 'target'}
      focus={open === linked ? link.focus : null}
      view={open === linked ? { models: link.focusModels || [], backdrops: [] } : null}
      onBack={() => {
        setLast(null); setLastName(null); setSelected(null); setFilter('')
        if (link) navigate(location.pathname, { replace: true, state: null })   // ссылка — один раз
      }} />
  }

  return (
    <div className={exiting ? 'page-exit' : 'page-enter'} style={{ background: '#080808', height: '100svh', display: 'flex', flexDirection: 'column', position: 'relative' }}>
      {BG}

      {/* header */}
      <div
        style={{
          position: 'sticky',
          top: 0,
          zIndex: 20,
          paddingTop: 'calc(13px + var(--tg-top))',
          paddingBottom: 12,
          // отступы заданы явно: классы Tailwind px-* перебивает сброс * { padding: 0 } в index.css
          paddingLeft: 16,
          paddingRight: 16,
          // 13.12: плотный фон вместо размытия (размытие над прокруткой грело телефон)
          background: 'linear-gradient(180deg, rgba(88,28,220,0.18) 0%, rgba(60,10,160,0.08) 100%), rgba(10,8,18,0.97)',
          borderBottom: '1px solid rgba(139,92,246,0.15)',
        }}
      >
        {/* одна строка: «назад» · Gifts + счётчик · лупа справа.
            Поиск раскрывается на всю строку поверх заголовка. */}
        <div style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 12, height: 38 }}>
          <button
            onClick={() => { setExiting(true); setTimeout(() => navigate(-1), 300) }}
            className="back-btn"
            style={{
              width: 32, height: 32, borderRadius: '50%',
              background: 'rgba(139,92,246,0.12)',
              border: '1px solid rgba(139,92,246,0.25)',
              color: '#a78bfa', display: 'flex', alignItems: 'center', justifyContent: 'center',
              cursor: 'pointer', flexShrink: 0,
            }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
              <polyline points="15 18 9 12 15 6"/>
            </svg>
          </button>

          <div style={{
            display: 'flex', alignItems: 'center', gap: 8, minWidth: 0,
            opacity: searchOpen ? 0 : 1,
            transition: 'opacity 200ms ease',
          }}>
            <h1 style={{
              fontSize: 26,
              fontWeight: 800,
              letterSpacing: '-0.5px',
              lineHeight: 1,
              background: 'linear-gradient(135deg, #ffffff 30%, #a78bfa 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
              margin: 0,
            }}>Gifts</h1>
            {!loadingCols && !colsError && (
              <span style={{
                fontSize: 11,
                fontWeight: 500,
                color: '#a78bfa',
                background: 'rgba(139,92,246,0.12)',
                border: '1px solid rgba(139,92,246,0.25)',
                borderRadius: 999,
                padding: '3px 10px',
                letterSpacing: '0.2px',
              }}>{collections.length} collections</span>
            )}
          </div>

          {/* слой поиска: от кнопки «назад» до правого края, лупа прижата вправо */}
          <div style={{
            position: 'absolute', left: 44, right: 0, top: 0, bottom: 0,
            display: 'flex', alignItems: 'center', justifyContent: 'flex-end',
            pointerEvents: 'none',
          }}>
            <AnimatedSearch value={filter} onChange={setFilter} onExpandedChange={setSearchOpen} />
          </div>
        </div>
      </div>

      {/* грид коллекций */}

      <div data-lazy-root className="flex-1 overflow-y-auto relative z-10" style={{ paddingTop: 10, paddingLeft: 16, paddingRight: 16, paddingBottom: 32 }}>
        {loadingCols ? (
          <div className="flex items-center justify-center py-20 gap-3 text-sm" style={{ color: 'rgba(167,139,250,0.5)' }}>
            <svg className="animate-spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
              <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
            </svg>
            Loading collections...
          </div>
        ) : colsError ? (
          // тот же вид, что у ошибки загрузки лотов в коллекции
          <div style={{
            background: 'rgba(239,68,68,0.08)', border: '1px solid rgba(239,68,68,0.2)',
            borderRadius: 14, padding: '16px', color: '#f87171', fontSize: 13, marginTop: 12,
            display: 'flex', flexDirection: 'column', gap: 12, alignItems: 'center', textAlign: 'center',
          }}>
            <span>Failed to load collections. Please try again.</span>
            <button
              onClick={retryCollections}
              style={{
                padding: '7px 20px', borderRadius: 999, fontSize: 12, fontWeight: 600,
                background: 'rgba(239,68,68,0.15)', border: '1px solid rgba(239,68,68,0.3)',
                color: '#f87171', cursor: 'pointer',
              }}
            >Try again</button>
          </div>
        ) : (
          <div className="grid grid-cols-4 gap-2">
            {filtered.map((col) => (
              <CollectionCard
                key={col.address || col.name}
                col={col}
                isNew={isNewCollection(col)}
                trend={trends[col.name]}
                onClick={() => setSelected(col)}
              />
            ))}

            {filtered.length === 0 && (
              <div className="col-span-4 flex justify-center py-16">
                <p className="text-gray-600 text-sm">Nothing found</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
