import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  MARKETS, askWriteAccess, canWatch, createWatch, deleteWatch, listWatches, sameSearch, setWatchActive,
} from '../../../../api/watches'
import { EyeGlyph } from '../../../equipment/Eye'
import useSheetDrag from '../../../../hooks/useSheetDrag'

// «Следить» (11.12.2026, макет «Следить: как это работает»): кнопка внизу экрана коллекции
// сохраняет ровно этот поиск (коллекция + модели + фоны) как слежку; сервер проверяет её
// раз в 30 с и бот пишет в чат (watcher.py). Уже следим за этим поиском — «Watching».
// Шторка: что ловить — три варианта, заранее ничего не выбрано (решение пользователя),
// и маркеты. Вне Telegram (нет подписи) кнопки нет. С 14.12 — только когда выбрана модель или цвет.

const MONO = "'JetBrains Mono', ui-monospace, monospace"
const VIOLET = '#a78bfa'

const listText = (arr, any) => !arr.length ? any
  : arr.length <= 3 ? arr.join(', ') : `${arr.slice(0, 3).join(', ')} +${arr.length - 3}`

const fmt = n => String(Math.round(n * 100) / 100)

function conditionText(w) {
  if (w.mode === 'cheaper') return w.price ? `Ping when under ${fmt(w.price)} TON` : 'Ping on any new lot'
  if (w.mode === 'price') return `Ping at ${fmt(w.price)} TON or less`
  return 'Ping on every new lot'
}

// hidden — экран ещё грузится или ошибка: кнопку не показываем, но список слежек не теряем
export default function WatchBar({ collection, models, backdrops, cheapest, hidden }) {
  const navigate = useNavigate()
  const [all, setAll] = useState(null)        // все слежки человека; null — ещё не знаем
  const [max, setMax] = useState(5)           // мест для слежек: 5, у владельца 10 (сервер)
  const [sheet, setSheet] = useState(false)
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
            <b style={{ fontSize: 15 }}>{mine ? (mine.active ? 'Watching' : 'Watch paused') : 'Overwatch this search'}</b>
            <span style={{ fontSize: 12, color: 'rgba(255,255,255,.58)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {mine ? conditionText(mine) : 'Telegram ping when a lot you want appears'}
            </span>
          </span>
          {mine && <span style={{ font: `700 12px ${MONO}`, color: '#c4b5fd' }}>EDIT</span>}
        </button>
      </div>

      {sheet && (
        <WatchSheet
          collection={collection} models={models} backdrops={backdrops} cheapest={cheapest}
          watch={mine} count={all.length} max={max}
          onClose={() => setSheet(false)}
          onChange={(items, close = true) => { setAll(items); if (close) setSheet(false) }}
          onEquipment={() => navigate('/equipment')}
        />
      )}
    </>
  )
}

function Option({ on, title, sub, onPick, children }) {
  return (
    <div style={{
      borderRadius: 14, border: `1px solid ${on ? 'rgba(167,139,250,.6)' : 'rgba(255,255,255,.1)'}`,
      background: on ? 'rgba(139,92,246,.12)' : 'transparent',
    }}>
      <button onClick={onPick} aria-pressed={on} style={{
        width: '100%', padding: '12px 14px', display: 'flex', gap: 12, textAlign: 'left',
        background: 'none', border: 0, color: '#fff', cursor: 'pointer', fontFamily: 'inherit',
      }}>
        <i aria-hidden="true" style={{
          width: 18, height: 18, flex: 'none', marginTop: 1, borderRadius: '50%', boxSizing: 'border-box',
          border: `2px solid ${on ? VIOLET : 'rgba(255,255,255,.3)'}`,
          background: on ? `radial-gradient(circle, ${VIOLET} 0 4px, transparent 5px)` : 'none',
        }} />
        <span style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
          <b style={{ fontSize: 14 }}>{title}</b>
          <span style={{ fontSize: 12, lineHeight: 1.35, color: 'rgba(255,255,255,.55)' }}>{sub}</span>
        </span>
      </button>
      {on && children}
    </div>
  )
}

const chip = active => ({
  height: 30, padding: '0 10px', borderRadius: 10, fontSize: 12, fontWeight: 700, cursor: 'pointer',
  fontFamily: 'inherit', display: 'flex', alignItems: 'center',
  background: active ? 'rgba(139,92,246,.16)' : 'transparent',
  border: `1px solid ${active ? 'rgba(139,92,246,.45)' : 'rgba(255,255,255,.14)'}`,
  color: active ? '#ddd6fe' : 'rgba(255,255,255,.45)',
})

function WatchSheet({ collection, models, backdrops, cheapest, watch, count, max = 5, onClose, onChange, onEquipment }) {
  const [mode, setMode] = useState(null)              // заранее ничего не выбрано
  const [price, setPrice] = useState('')
  const [markets, setMarkets] = useState(MARKETS)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [muted, setMuted] = useState(false)           // человек не разрешил боту писать
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)        // смахнуть вниз — закрыть (за любое место)

  const priceNum = Number(String(price).replace(',', '.'))
  const ready = mode && markets.length && (mode !== 'price' || priceNum > 0) && !busy

  async function run(job, close = true) {
    setBusy(true)
    setError('')
    try {
      await job()
      onChange((await listWatches()).items, close)
      setBusy(false)
    } catch (e) {
      setError(e.status === 409 ? 'You already have 5 watches — remove one in Equipment' : e.message)
      setBusy(false)
    }
  }

  async function start() {
    const allowed = await askWriteAccess()
    if (!allowed) setMuted(true)        // слежку всё равно ставим; шторка остаётся с подсказкой
    await run(() => createWatch({
      collection, models, backdrops, markets, mode,
      // «дешевле, чем сейчас» — порог тот, что человек видит на экране: сервер не ищет его сам
      price: mode === 'price' ? priceNum : mode === 'cheaper' ? (cheapest || null) : null,
    }), allowed)
  }

  const toggleMarket = m => setMarkets(prev => prev.includes(m) ? prev.filter(x => x !== m) : MARKETS.filter(x => x === m || prev.includes(x)))
  const quick = cheapest ? [['floor', 1], ['−5%', 0.95], ['−10%', 0.9]] : []

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 40 }}>
      <button ref={backdropRef} aria-label="Close" onClick={onClose} style={{ position: 'absolute', inset: 0, border: 0, background: 'rgba(0,0,0,.6)' }} />
      {/* выезд снизу без fill-mode: иначе анимация держала бы transform, и шторку нельзя было бы тянуть */}
      <style>{'@keyframes ow-watch-up { from { transform: translateY(100%) } to { transform: translateY(0) } }'}</style>
      <div ref={sheetRef} style={{
        animation: 'ow-watch-up .28s cubic-bezier(.2,.8,.2,1)', overscrollBehavior: 'contain',
        position: 'absolute', left: 0, right: 0, bottom: 0, maxHeight: '88svh', overflowY: 'auto',
        borderRadius: '24px 24px 0 0', background: '#13121b', borderTop: '1px solid rgba(167,139,250,.3)',
        padding: '12px 16px calc(20px + env(safe-area-inset-bottom))', display: 'flex', flexDirection: 'column', gap: 14,
        color: '#fff', fontFamily: 'Manrope, system-ui, sans-serif',
      }}>
        <i aria-hidden="true" style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 2, background: 'rgba(255,255,255,.2)' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <EyeGlyph on />
          <b style={{ fontSize: 20 }}>{watch ? 'Your watch' : 'Overwatch this search'}</b>
        </div>

        <div style={{ borderRadius: 14, background: 'rgba(255,255,255,.04)', border: '1px solid rgba(255,255,255,.08)', padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 4 }}>
          <b style={{ fontSize: 14 }}>{collection}</b>
          <span style={{ fontSize: 12, lineHeight: 1.4, color: 'rgba(255,255,255,.6)' }}>
            {listText(models, 'Any model')} · {listText(backdrops, 'any backdrop')}
          </span>
          {watch && <span style={{ fontSize: 12, color: '#c4b5fd' }}>{conditionText(watch)} · {watch.markets.join(', ')}</span>}
        </div>

        {watch ? (
          <>
            <button onClick={() => run(() => setWatchActive(watch.id, !watch.active))} disabled={busy} style={{
              height: 50, borderRadius: 16, border: '1px solid rgba(167,139,250,.45)', background: 'rgba(139,92,246,.12)',
              color: '#fff', font: '800 15px "Manrope Variable", Manrope, sans-serif', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10, cursor: 'pointer',
            }}>
              <EyeGlyph on={!watch.active} />{watch.active ? 'Pause watching' : 'Resume watching'}
            </button>
            <button onClick={() => run(() => deleteWatch(watch.id))} disabled={busy} style={{
              height: 50, borderRadius: 16, border: '1px solid rgba(248,113,113,.4)', background: 'none',
              color: '#fca5a5', font: '800 15px "Manrope Variable", Manrope, sans-serif', cursor: 'pointer',
            }}>Stop watching</button>
            <button onClick={onEquipment} style={{ background: 'none', border: 0, color: VIOLET, font: '700 13px "Manrope Variable", Manrope, sans-serif', cursor: 'pointer' }}>
              All watches in Equipment ›
            </button>
          </>
        ) : (
          <>
            <span style={{ font: `700 10px ${MONO}`, letterSpacing: '.14em', color: 'rgba(255,255,255,.45)' }}>PING ME WHEN</span>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <Option on={mode === 'cheaper'} onPick={() => setMode('cheaper')} title="Cheaper than now"
                sub={cheapest ? `A lot under ${fmt(cheapest)} TON — the cheapest in this search right now` : 'Nothing for sale right now — any new lot'} />
              <Option on={mode === 'price'} onPick={() => setMode('price')} title="Under my price" sub="A lot at your price or cheaper">
                <div style={{ padding: '0 14px 12px 44px', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6, height: 34, padding: '0 10px', borderRadius: 10, border: '1px solid rgba(255,255,255,.18)' }}>
                    <input value={price} onChange={e => setPrice(e.target.value)} inputMode="decimal" placeholder="0.00" aria-label="Your price in TON"
                      style={{ width: 70, background: 'none', border: 0, outline: 'none', color: '#fff', font: '700 15px "Manrope Variable", Manrope, sans-serif', userSelect: 'text', WebkitUserSelect: 'text' }} />
                    <span style={{ fontSize: 12, color: 'rgba(255,255,255,.5)' }}>TON</span>
                  </label>
                  {quick.map(([t, k]) => (
                    <button key={t} onClick={() => setPrice(fmt(cheapest * k))} style={chip(false)}>{t}</button>
                  ))}
                </div>
              </Option>
              <Option on={mode === 'any'} onPick={() => setMode('any')} title="Any new listing" sub="Every new lot that fits, whatever the price" />
            </div>

            <span style={{ font: `700 10px ${MONO}`, letterSpacing: '.14em', color: 'rgba(255,255,255,.45)' }}>MARKETS</span>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {MARKETS.map(m => (
                <button key={m} onClick={() => toggleMarket(m)} aria-pressed={markets.includes(m)} style={chip(markets.includes(m))}>{m}</button>
              ))}
            </div>

            <button onClick={start} disabled={!ready} style={{
              height: 52, borderRadius: 16, border: 0, cursor: ready ? 'pointer' : 'default',
              background: ready ? '#7c3aed' : 'rgba(124,58,237,.3)', color: ready ? '#fff' : 'rgba(255,255,255,.5)',
              font: '800 16px "Manrope Variable", Manrope, sans-serif',
            }}>{busy ? 'Saving…' : 'Start watching'}</button>
            <span style={{ textAlign: 'center', fontSize: 12, color: 'rgba(255,255,255,.45)' }}>
              Checked every 30 s · free · {count} / {max} watches
            </span>
          </>
        )}

        {muted && <span style={{ fontSize: 12, color: '#fbbf24', textAlign: 'center' }}>Messages are off — allow them in the Overwatch bot chat to get pings</span>}
        {error && <span role="alert" style={{ fontSize: 13, color: '#fca5a5', textAlign: 'center' }}>{error}</span>}
      </div>
    </div>
  )
}
