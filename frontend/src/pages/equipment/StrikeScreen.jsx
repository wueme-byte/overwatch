import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { fetchCollections } from '../../api/collections'
import { fetchListings } from '../../api/listings'
import { strikeList, strikeAdd, strikeActive } from '../../api/strike'
import { gram, NANO } from '../../api/vault'
import { backdropCss } from '../../lib/backdropColors'
import CollectionPicker from './CollectionPicker'
import ModelPicker from './ModelPicker'
import './strike.css'

/* Strike (для людей — AUTOBUY, 23.12) — автовыкуп (21.12.2026, макет «Strike v2» на холсте кошелька). Фиолетовый с молнией:
   единственный инструмент, который тратит деньги, — и это видно.
   Два вида: список Strike человека (ARMED / PAUSED, куплено x/y, последние выстрелы HIT/MISS)
   и настройка: подарок, модели, фоны, где покупать (All markets), правило цены (не дороже X
   или на N% ниже флора), сколько штук, срок работы, итог «заплатишь не больше» и хватает ли Vault.
   Покупает кассир (vault/cashier.py + strike/engine.py); здесь — только заявки. */

// Площадки: работающие приходят с сервера (markets), остальные — «скоро»
const ALL_MARKETS = [['portals', 'Portals'], ['getgems', 'GetGems'], ['mrkt', 'MRKT'], ['telegram', 'Telegram']]
const RUNS = [['1H', 1], ['24H', 24], ['7D', 168], ['∞', 0]]

const Bolt = ({ size = 16, color = 'currentColor' }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill={color} aria-hidden="true"><path d="M13 2L4 14h7l-1 8 9-12h-7z" /></svg>
)

function left(ts, now) {
  if (!ts) return '∞'
  const h = (ts * 1000 - now) / 3600e3
  if (h <= 0) return 'ENDED'
  return h >= 48 ? `${Math.round(h / 24)}D LEFT` : h >= 1 ? `${Math.round(h)}H LEFT` : `${Math.max(1, Math.round(h * 60))}M LEFT`
}

const pct = (a, b) => (b ? ((a - b) / b) * 100 : null)

export default function StrikeScreen({ onClose }) {
  const [data, setData] = useState(null)       // ответ кассира
  const [view, setView] = useState('list')     // 'list' | 'new'
  const [error, setError] = useState('')

  const load = () => strikeList().then(d => { setData(d); setError('') }).catch(e => setError(e.status === 403 ? 'closed' : 'offline'))
  useEffect(() => { load() }, [])

  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return createPortal(
    <div className="stk" role="dialog" aria-label="Autobuy">
      <div className="stk-in">
        <div className="stk-head">
          <button className="stk-back" aria-label="Back" onClick={view === 'new' ? () => setView('list') : onClose}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><polyline points="15 18 9 12 15 6" /></svg>
          </button>
          <span className="stk-badge"><Bolt size={20} color="#a78bfa" /></span>
          <span style={{ flex: 1, minWidth: 0 }}>
            <b className="stk-title">AUTOBUY</b>
            <span className="stk-sub">
              {view === 'new' ? 'Buys new listings the second they appear'
                : data ? `${data.strikes.filter(s => s.active && s.bought < s.qty).length} armed · Vault ${gram(data.balance)}` : 'Loading…'}
            </span>
          </span>
          {view === 'list' && data && <button className="stk-new" onClick={() => setView('new')}>+ NEW</button>}
        </div>

        {error && <p className="stk-note">{error === 'closed' ? 'Autobuy is not open for you yet.' : 'Autobuy is offline — try again in a minute.'}</p>}
        {data?.paused && <p className="stk-note warn">Paused for a moment — nothing is being bought.</p>}

        {data && view === 'list' && <StrikeList data={data} reload={load} onNew={() => setView('new')} />}
        {data && view === 'new' && <StrikeNew data={data} onDone={() => { load(); setView('list') }} />}
      </div>
    </div>,
    document.body,
  )
}

function StrikeList({ data, reload, onNew }) {
  const [busy, setBusy] = useState(0)
  const [failed, setFailed] = useState(0)       // у какой заявки не переключилось
  const [now] = useState(() => Date.now())      // «сейчас» — один раз за открытие (чистая отрисовка)
  const toggle = async s => {
    setBusy(s.id); setFailed(0)
    // не вышло — говорим прямо: человек уверен, что поставил на паузу, а Autobuy продолжил бы покупать
    try { await strikeActive(s.id, !s.active); await reload() } catch { setFailed(s.id) }
    setBusy(0)
  }
  if (!data.strikes.length) {
    return (
      <button className="stk-empty" onClick={onNew}>
        <Bolt size={28} color="#a78bfa" />
        <b>Set up your first Autobuy</b>
        <span>Pick a gift and a price — Overwatch buys it the second it’s listed.</span>
      </button>
    )
  }
  return (
    <>
      {[...data.strikes].reverse().map(s => {
        const done = s.bought >= s.qty
        const ended = s.expires && s.expires * 1000 < now
        const armed = s.active && !done && !ended
        const status = done ? 'DONE' : ended ? 'ENDED' : armed ? `ARMED · ${left(s.expires, now)}` : 'PAUSED'
        return (
          <div key={s.id} className={`stk-card${armed ? ' armed' : ''}`}>
            <div className="stk-row">
              <span style={{ flex: 1, minWidth: 0 }}>
                <b className="stk-name">{s.collection}</b>
                <span className="stk-dim">
                  {s.models.length ? s.models.join(', ') : 'Any model'} · {s.backdrops.length ? s.backdrops.join(', ') : 'Any backdrop'}
                </span>
              </span>
              <span style={{ textAlign: 'right' }}>
                <b className="stk-price">{s.under_pct ? `−${s.under_pct}% floor` : `≤ ${gram(s.max_price)}`}</b>
                <span className="stk-mono">{s.bought} / {s.qty} BOUGHT</span>
              </span>
            </div>
            <div className="stk-row stk-mono">
              <i className={`stk-dot${armed ? ' on' : ''}`} />
              <span style={{ color: armed ? '#a78bfa' : '#8a93a3' }}>{status}</span>
              <span style={{ flex: 1 }} />
              {!done && !ended && (
                <button className="stk-link" disabled={busy === s.id} onClick={() => toggle(s)}>{s.active ? 'PAUSE' : 'RESUME'}</button>
              )}
            </div>
            {failed === s.id && (
              <p className="stk-note warn" role="alert">
                {s.active ? 'Not paused — it can still buy. Tap PAUSE again.' : 'Not resumed — tap RESUME again.'}
              </p>
            )}
          </div>
        )
      })}
      {data.shots?.length > 0 && (
        <div className="stk-shots">
          <span className="stk-label">LAST SHOTS</span>
          {data.shots.map((h, i) => {
            const hit = h.result === 'bought'
            const after = h.done_at && (h.listed_at || h.seen_at) ? (h.done_at - (h.listed_at || h.seen_at)).toFixed(1) : null
            return (
              <div key={i} className="stk-shot">
                <i className="stk-dot" style={{ background: hit ? '#34e07a' : '#ff4d5e' }} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <b>{h.gift}</b>
                  <span className="stk-mono">{hit ? `bought ${gram(h.price)}${after ? ` · ${after}s after listing` : ''}` : 'someone was faster · money returned'}</span>
                </span>
                <b className="stk-mono" style={{ color: hit ? '#34e07a' : '#ff4d5e' }}>{hit ? 'HIT' : 'MISS'}</b>
              </div>
            )
          })}
        </div>
      )}
    </>
  )
}

let colsCache = null

function StrikeNew({ data, onDone }) {
  const [cols, setCols] = useState(colsCache || [])
  const [collection, setCollection] = useState('')
  const [models, setModels] = useState([])
  const [backdrops, setBackdrops] = useState([])
  const [allBackdrops, setAllBackdrops] = useState([])
  const [bdOpen, setBdOpen] = useState(false)
  const [bdQ, setBdQ] = useState('')
  const [allMarkets, setAllMarkets] = useState(true)
  const [markets, setMarkets] = useState(data.markets)
  const [rule, setRule] = useState('max')             // 'max' | 'floor'
  const [price, setPrice] = useState('')
  const [under, setUnder] = useState('10')
  const [qty, setQty] = useState(1)
  const [hours, setHours] = useState(0)
  const [floors, setFloors] = useState({ col: null, model: null, fits: null })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (colsCache) return
    fetchCollections().then(c => { colsCache = c; setCols(c) }).catch(() => {})
  }, [])

  // фоны коллекции и флор коллекции
  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchListings({ collection, page: 1, pageSize: 1 }).then(r => {
      if (!alive) return
      setAllBackdrops(r.backdrops || [])
      setFloors(f => ({ ...f, col: r.items?.[0] ? Number(r.items[0].price_ton) : null }))
    }).catch(() => {})
    return () => { alive = false }
  }, [collection])

  const maxTon = rule === 'max' ? parseFloat(price.replace(',', '.')) || 0
    : floors.col ? floors.col * (100 - (parseFloat(under) || 0)) / 100 : 0

  // флор выбранных моделей и «сколько лотов подходит прямо сейчас»
  useEffect(() => {
    if (!collection) return
    let alive = true
    const t = setTimeout(() => {
      const q = models.length ? fetchListings({ collection, model: models, page: 1, pageSize: 1 }) : Promise.resolve(null)
      q.then(r => alive && setFloors(f => ({ ...f, model: r?.items?.[0] ? Number(r.items[0].price_ton) : null }))).catch(() => {})
      if (maxTon > 0) {
        fetchListings({ collection, model: models, backdrop: backdrops, maxTon, page: 1, pageSize: 1 })
          .then(r => alive && setFloors(f => ({ ...f, fits: r.total }))).catch(() => {})
      } else setFloors(f => ({ ...f, fits: null }))
    }, 350)
    return () => { alive = false; clearTimeout(t) }
  }, [collection, models, backdrops, maxTon])

  const pickCollection = c => { setCollection(c); setModels([]); setBackdrops([]); setFloors({ col: null, model: null, fits: null }) }
  // доставка у площадок разная — считаем по самой дорогой из выбранных
  const chosen = allMarkets ? data.markets : markets
  const fee = Math.max(0, ...chosen.map(m => data.fees?.[m] ?? data.delivery_fee))
  const maxNano = Math.round(maxTon * NANO)
  const total = (maxNano + fee) * qty
  const covers = maxNano > 0 ? Math.floor(data.balance / (maxNano + fee)) : 0
  const vsModel = pct(maxTon, floors.model)
  const vsCol = pct(maxTon, floors.col)
  const ready = collection && maxNano > 0 && (allMarkets || markets.length)
  const shownBackdrops = useMemo(() => {
    const q = bdQ.trim().toLowerCase()
    return q ? allBackdrops.filter(b => b.toLowerCase().includes(q)) : allBackdrops
  }, [allBackdrops, bdQ])

  const arm = async () => {
    if (!ready || busy) return
    setBusy(true); setErr('')
    try {
      await strikeAdd({
        collection, models, backdrops, qty, hours,
        markets: allMarkets ? data.markets : markets,
        max_price: rule === 'max' ? maxNano : 1_000_000 * NANO,
        under_pct: rule === 'floor' ? parseFloat(under) || 0 : 0,
      })
      onDone()
    } catch (e) {
      setErr(e.code === 'limit' ? 'Up to 10 Autobuys at once' : e.code === 'amount' ? 'Check the price' : 'Couldn’t arm — try again')
    } finally { setBusy(false) }
  }

  return (
    <>
      {/* без clip-path: скошенные углы обрезали бы окна выбора коллекции и моделей (они position:fixed
          внутри этого блока) — 21.12 владелец: «Pick a collection — непонятно что происходит» */}
      <div className="stk-card open">
        <span className="stk-label">WHAT TO BUY</span>
        <CollectionPicker cols={cols} value={collection} onChange={pickCollection} color="#a78bfa" label="Collection" />
        {collection && (
          <>
            <span className="stk-dim">FLOOR {floors.col != null ? floors.col.toFixed(2) : '…'}{floors.model != null ? ` · MODEL FLOOR ${floors.model.toFixed(2)}` : ''}</span>
            <span className="stk-label">MODELS</span>
            {/* key — новая коллекция = новый выбор моделей (иначе мелькали модели прошлой коллекции) */}
            <ModelPicker key={collection} collection={collection} value={models} onChange={setModels} color="#a78bfa" />
            <span className="stk-label">BACKDROPS</span>
            {/* фонов в коллекции до ~80 — свёрнуты: выбранные + «Choose ›», раскрываются со строкой поиска */}
            <div className="stk-chips">
              {!bdOpen && (
                <>
                  {!backdrops.length && <span className="stk-chip on">Any backdrop</span>}
                  {backdrops.map(b => (
                    <button key={b} className="stk-chip on" onClick={() => setBackdrops(x => x.filter(y => y !== b))}>
                      <i style={{ background: backdropCss(b) }} />{b} ×
                    </button>
                  ))}
                  <button className="stk-chip" onClick={() => setBdOpen(true)}>Choose ›</button>
                </>
              )}
            </div>
            {bdOpen && (
              <div className="stk-bd">
                <input className="stk-search" placeholder="Search backdrop" value={bdQ} onChange={e => setBdQ(e.target.value)} />
                <div className="stk-chips stk-bd-list">
                  <button className={`stk-chip${!backdrops.length ? ' on' : ''}`} onClick={() => setBackdrops([])}>Any</button>
                  {shownBackdrops.map(b => (
                    <button key={b} className={`stk-chip${backdrops.includes(b) ? ' on' : ''}`}
                      onClick={() => setBackdrops(x => x.includes(b) ? x.filter(y => y !== b) : [...x, b])}>
                      <i style={{ background: backdropCss(b) }} />{b}
                    </button>
                  ))}
                </div>
                <button className="stk-chip on" style={{ alignSelf: 'flex-end' }} onClick={() => { setBdOpen(false); setBdQ('') }}>Done</button>
              </div>
            )}
          </>
        )}
      </div>

      <div className="stk-card">
        <div className="stk-row"><span className="stk-label">WHERE TO BUY</span><span className="stk-mono" style={{ color: '#34e07a' }}>WHEREVER IT SHOWS UP FIRST</span></div>
        <button className={`stk-all${allMarkets ? ' on' : ''}`} onClick={() => setAllMarkets(a => !a)}>
          <Bolt /><b>All markets</b><i>{allMarkets ? '✓' : ''}</i>
        </button>
        <div className="stk-chips">
          {ALL_MARKETS.map(([id, name]) => {
            const live = data.markets.includes(id)
            const on = live && (allMarkets || markets.includes(id))
            return (
              <button key={id} className={`stk-chip${on ? ' on' : ''}`} disabled={!live || allMarkets}
                onClick={() => setMarkets(x => x.includes(id) ? x.filter(y => y !== id) : [...x, id])}>
                {live && <i className="stk-live" />}{name}{!live && <em>SOON</em>}
              </button>
            )
          })}
        </div>
      </div>

      <div className="stk-card strong">
        <span className="stk-label">HOW MUCH TO PAY</span>
        <div className="stk-seg">
          <button className={rule === 'max' ? 'on' : ''} onClick={() => setRule('max')}>UP TO A PRICE</button>
          <button className={rule === 'floor' ? 'on' : ''} onClick={() => setRule('floor')}>% UNDER CHEAPEST</button>
        </div>
        {rule === 'max' ? (
          <label className="stk-amt"><span>Pay at most</span>
            <input inputMode="decimal" placeholder="0.00" value={price} onChange={e => setPrice(e.target.value.replace(/[^\d.,]/g, ''))} />
            <em>GRAM</em></label>
        ) : (
          <label className="stk-amt"><span>Under the cheapest by</span>
            <input inputMode="decimal" value={under} onChange={e => setUnder(e.target.value.replace(/[^\d.]/g, '').slice(0, 4))} />
            <em>%</em></label>
        )}
        {maxTon > 0 && (
          <div className="stk-chips">
            {rule === 'floor' && <span className="stk-hint">now ≤ {maxTon.toFixed(2)} · follows the floor</span>}
            {vsModel != null && <span className={`stk-hint${vsModel > 0 ? ' bad' : ''}`}>{vsModel > 0 ? '+' : ''}{vsModel.toFixed(1)}% vs model floor</span>}
            {vsCol != null && rule === 'max' && <span className={`stk-hint${vsCol > 0 ? ' bad' : ''}`}>{vsCol > 0 ? '+' : ''}{vsCol.toFixed(1)}% vs floor</span>}
          </div>
        )}
        <div className="stk-row">
          <b style={{ fontSize: 13 }}>How many</b>
          <span className="stk-step">
            <button aria-label="Fewer" onClick={() => setQty(q => Math.max(1, q - 1))}>−</button>
            <b>{qty}</b>
            <button aria-label="More" onClick={() => setQty(q => Math.min(100, q + 1))}>+</button>
          </span>
        </div>
      </div>

      {floors.fits > 0 && (
        <div className="stk-card amber">
          <div className="stk-row"><i className="stk-dot on" style={{ background: '#ffb547' }} />
            <b style={{ flex: 1, fontSize: 13 }}>{floors.fits} {floors.fits === 1 ? 'lot fits' : 'lots fit'} your rule right now</b></div>
          <span className="stk-dim">Autobuy catches new listings — these are already on sale, open them in Search to grab now.</span>
        </div>
      )}

      <div className="stk-card">
        <span className="stk-label">FOR HOW LONG</span>
        <div className="stk-seg">
          {RUNS.map(([t, h]) => <button key={t} className={hours === h ? 'on' : ''} onClick={() => setHours(h)}>{t}</button>)}
        </div>
      </div>

      <div className="stk-sum">
        <div><span>{qty} × ({maxNano ? gram(maxNano) : '—'} + {gram(fee)} delivery)</span><span>{maxNano ? gram(total) : '—'}</span></div>
        <div className="strong"><span>You pay at most</span><span>{maxNano ? `${gram(total)} GRAM` : '—'}</span></div>
        <div className={`stk-ammo${covers >= qty ? ' ok' : ''}`}>
          <Bolt size={14} color={covers >= qty ? '#34e07a' : '#ffb547'} />
          <span>Vault <b>{gram(data.balance)}</b> — {maxNano ? (covers >= qty ? <>enough for <b className="g">{qty} {qty === 1 ? 'strike' : 'strikes'}</b></> : <>enough for <b className="a">{covers}</b> of {qty} — top up Vault</>) : 'set a price'}</span>
        </div>
      </div>

      {err && <p className="stk-note warn">{err}</p>}
      <button className="stk-arm" disabled={!ready || busy} onClick={arm}><Bolt size={18} color="#0b0716" />{busy ? 'ARMING…' : 'START AUTOBUY'}</button>
    </>
  )
}
