import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { canWatch, listWatches, sameSearch } from '../../../../api/watches'
import { EyeGlyph } from '../../../equipment/Eye'
import { cfgLangOf } from '../../../equipment/cfgText'
import { conditionText, searchText } from '../../../equipment/searchText'
import { initialLang, saveLang } from '../../../equipment/toolInfo'
import WatchSheet from './WatchSheet'

// «Следить» (11.12.2026, макет «Следить: как это работает»): кнопка внизу экрана коллекции
// сохраняет ровно этот поиск (коллекция + модели + фоны) как слежку; сервер проверяет её
// раз в 30 с и бот пишет в чат (watcher.py). Уже следим за этим поиском — «Watching».
// Шторка — WatchSheet.jsx. Вне Telegram (нет подписи) кнопки нет. С 14.12 — только когда выбрана модель или цвет.

const MONO = "'JetBrains Mono', ui-monospace, monospace"

// hidden — экран ещё грузится или ошибка: кнопку не показываем, но список слежек не теряем
export default function WatchBar({ collection, models, backdrops, cheapest, hidden }) {
  const navigate = useNavigate()
  const [all, setAll] = useState(null)        // все слежки человека; null — ещё не знаем
  const [max, setMax] = useState(5)           // мест для слежек: 5, у владельца 10 (сервер)
  const [sheet, setSheet] = useState(false)
  const [lang, setLangState] = useState(() => cfgLangOf(initialLang()))
  const setLang = id => { setLangState(id); saveLang(id) }
  const tx = searchText(lang).sniper
  const allowed = canWatch()

  useEffect(() => {
    if (!allowed) return
    let alive = true
    listWatches().then(r => { if (alive) { setAll(r.items); setMax(r.max || 5) } }).catch(() => alive && setAll([]))
    return () => { alive = false }
  }, [allowed])

  if (!allowed || all === null || hidden) return null
  const mine = all.find(w => sameSearch(w, collection, models, backdrops))
  // 14.12 (владелец): следить за всей коллекцией (сотни лотов) смысла нет — кнопка появляется, когда
  // выбрана модель или цвет. Уже есть слежка за этим поиском (хоть и без фильтров) — кнопка видна, чтобы её править
  if (!mine && !models.length && !backdrops.length) return null

  const mineText = mine?.active ? tx.watching : tx.paused
  return (
    <>
      {/* появляется снизу, когда выбрали модель или цвет */}
      <style>{'@keyframes ow-watchbar-in { from { transform: translateY(110%); opacity: 0 } }'}</style>
      <div style={{ position: 'relative', zIndex: 12, padding: '8px 12px calc(12px + env(safe-area-inset-bottom))',
        animation: 'ow-watchbar-in .32s cubic-bezier(.2,.8,.2,1)' }}>
        <button onClick={() => setSheet(true)} style={{
          width: '100%', minHeight: 58, borderRadius: 18, padding: '0 16px', cursor: 'pointer', textAlign: 'left',
          display: 'flex', alignItems: 'center', gap: 12, color: '#fff', fontFamily: 'inherit',
          background: mine ? 'rgba(24,18,40,.96)' : 'rgba(139,92,246,.14)',
          border: `1.5px solid ${mine ? 'rgba(167,139,250,.55)' : 'rgba(167,139,250,.6)'}`,
          boxShadow: mine && mine.active ? '0 0 22px rgba(139,92,246,.3)' : 'none',
        }}>
          <EyeGlyph on={!!mine?.active} />
          <span style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 2 }}>
            <b style={{ fontSize: 15 }}>{mine ? mineText : 'Overwatch this search'}</b>
            <span style={{ fontSize: 12, color: 'rgba(255,255,255,.58)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {mine ? conditionText(mine, tx) : tx.bar}
            </span>
          </span>
          {mine && <span style={{ font: `700 12px ${MONO}`, color: '#c4b5fd' }}>{tx.edit}</span>}
        </button>
      </div>

      {sheet && (
        <WatchSheet
          collection={collection} models={models} backdrops={backdrops} cheapest={cheapest}
          watch={mine} lang={lang} setLang={setLang} count={all.length} max={max}
          onClose={() => setSheet(false)}
          onChange={(items, close = true) => { setAll(items); if (close) setSheet(false) }}
          onEquipment={() => navigate('/equipment')}
        />
      )}
    </>
  )
}
