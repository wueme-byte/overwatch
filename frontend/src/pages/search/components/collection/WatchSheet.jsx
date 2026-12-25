import { useRef, useState } from 'react'
import { MARKETS } from '../../../../lib/markets'
import { askWriteAccess, createWatch, deleteWatch, listWatches, setWatchActive } from '../../../../api/watches'
import useSheetDrag from '../../../../hooks/useSheetDrag'
import Emblem from '../../../equipment/Emblem'
import Flags from '../../../equipment/Flags'
import MarketsField from '../../../equipment/MarketsField'
import { cfgText } from '../../../equipment/cfgText'
import { conditionText, searchText } from '../../../equipment/searchText'
import { TOOLS } from '../../../equipment/tools'

// Шторка Sniper («Overwatch this search», 11.12.2026). 21.12 — в том же виде, что настройка
// остальных инструментов (ToolConfig): зелёная, шаги с номерами, маркеты одной строкой, EN/RU/UK.
// Что ловить — три варианта, заранее ничего не выбрано (решение пользователя).
const SNIPER = TOOLS.find(t => t.id === 'sniper')
const C = SNIPER.color

function listText(arr, any) {
  if (!arr.length) return any
  return arr.length <= 3 ? arr.join(', ') : `${arr.slice(0, 3).join(', ')} +${arr.length - 3}`
}

const fmt = n => String(Math.round(n * 100) / 100)

function Option({ on, text: [title, sub], onPick, children }) {
  return (
    <div className={`eq-opt${on ? ' on' : ''}`}>
      <button onClick={onPick} aria-pressed={on}>
        <i aria-hidden="true" />
        <span><b>{title}</b><small>{sub}</small></span>
      </button>
      {on && children}
    </div>
  )
}

const Step = ({ n, children }) => (
  <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
    <b className="eq-step-n" style={{ color: C, background: `${C}26` }}>{n}</b>
    <b style={{ fontSize: 14.5, fontWeight: 800 }}>{children}</b>
  </div>
)

export default function WatchSheet({ collection, models, backdrops, cheapest, watch, count, max = 5, lang, setLang, onClose, onChange, onEquipment }) {
  const [mode, setMode] = useState(null)              // заранее ничего не выбрано
  const [price, setPrice] = useState('')
  const [markets, setMarkets] = useState(MARKETS)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [muted, setMuted] = useState(false)           // человек не разрешил боту писать
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)        // смахнуть вниз — закрыть (за любое место)

  const all = searchText(lang)
  const tx = all.sniper
  const { ui } = cfgText(lang)
  const priceNum = Number(String(price).replace(',', '.'))
  const ready = mode && markets.length && (mode !== 'price' || priceNum > 0) && !busy

  async function run(job, close = true) {
    setBusy(true)
    setError('')
    try {
      await job()
      onChange((await listWatches()).items, close)
    } catch (e) {
      setError(e.status === 409 ? all.full(max) : (e.message || ui.failed))
    }
    setBusy(false)
  }

  async function start() {
    const allowed = await askWriteAccess()
    if (!allowed) setMuted(true)        // слежку всё равно ставим; шторка остаётся с подсказкой
    await run(() => createWatch({
      collection, models, backdrops, markets, mode,
      // «дешевле, чем сейчас» — порог тот, что человек видит на экране: сервер не ищет его сам
      price: { price: priceNum, cheaper: cheapest || null }[mode] ?? null,
    }), allowed)
  }

  const quick = cheapest ? [[tx.cheapest, 1], ['−5%', 0.95], ['−10%', 0.9]] : []

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 40 }}>
      <button ref={backdropRef} aria-label="Close" onClick={onClose} style={{ position: 'absolute', inset: 0, border: 0, background: 'rgba(0,0,0,.6)' }} />
      <div ref={sheetRef} className="eq-sheet" style={{ '--c': C }}>
        <i aria-hidden="true" style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 2, background: 'rgba(255,255,255,.2)' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <Emblem t={SNIPER} size={28} live />
          <b style={{ fontSize: 20, flex: 1 }}>{SNIPER.name}</b>
          <Flags short lang={lang} onPick={setLang} />
        </div>

        {!watch && <Step n={1}>{tx.what}</Step>}
        <div className="eq-what">
          <b>{collection}</b>
          <span>{listText(models, tx.anyModel)} · {listText(backdrops, tx.anyBackdrop)}</span>
          {watch && <span style={{ color: C }}>{conditionText(watch, tx)} · {watch.markets.length === MARKETS.length ? ui.marketsAll(MARKETS.length) : watch.markets.join(', ')}</span>}
        </div>

        {watch && error && <span role="alert" className="eq-err">{error}</span>}
        {watch ? (
          <>
            <button onClick={() => run(() => setWatchActive(watch.id, !watch.active))} disabled={busy}
              className="eq-deploy" style={{ background: C }}>{watch.active ? tx.pause : tx.resume}</button>
            <button onClick={() => run(() => deleteWatch(watch.id))} disabled={busy} className="eq-sheet-del">{tx.stop}</button>
            <button onClick={onEquipment} className="eq-sheet-del" style={{ color: 'rgba(255,255,255,.6)' }}>{tx.all}</button>
          </>
        ) : (
          <>
            <Step n={2}>{tx.when}</Step>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <Option on={mode === 'cheaper'} onPick={() => setMode('cheaper')} text={[tx.cheaper[0], tx.cheaper[1](cheapest ? fmt(cheapest) : null)]} />
              <Option on={mode === 'price'} onPick={() => setMode('price')} text={tx.price}>
                <div style={{ padding: '0 14px 12px 44px', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
                  <label className="eq-select" style={{ width: 100, height: 36, boxSizing: 'border-box' }}>
                    <input value={price} onChange={e => setPrice(e.target.value)} inputMode="decimal" placeholder="0.00" aria-label={tx.price[0]} />
                    <span>GRAM</span>
                  </label>
                  {quick.map(([t, k]) => (
                    <button key={t} onClick={() => setPrice(fmt(cheapest * k))} className="eq-chip">{t}</button>
                  ))}
                </div>
              </Option>
              <Option on={mode === 'any'} onPick={() => setMode('any')} text={tx.any} />
            </div>
            <MarketsField label={cfgText(lang).field('sniper', 'markets').label} options={MARKETS} value={markets} onChange={setMarkets} color={C} ui={ui} />
            {error && <span role="alert" className="eq-err">{error}</span>}
            <button onClick={start} disabled={!ready} className="eq-deploy" style={ready ? { background: C } : undefined}>{busy ? ui.saving : ui.start}</button>
            <span style={{ textAlign: 'center', fontSize: 12, color: 'rgba(255,255,255,.45)' }}>{tx.foot(count, max)}</span>
          </>
        )}

        {muted && <span style={{ fontSize: 12, color: '#fbbf24', textAlign: 'center' }}>{all.muted}</span>}
      </div>
    </div>
  )
}
