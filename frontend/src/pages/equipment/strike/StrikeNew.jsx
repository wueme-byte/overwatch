import { useEffect, useRef, useState } from 'react'
import { fetchCollections } from '../../../api/collections'
import { strikeAdd } from '../../../api/strike'
import { NANO } from '../../../api/vault'
import { requestId } from '../../../lib/requestId'
import CollectionPicker from '../CollectionPicker'
import ModelPicker from '../ModelPicker'
import BackdropPick from './BackdropPick'
import Bolt from './Bolt'
import { MarketPick, PayRule, StrikeTotal, ChainPick } from './StrikeForm'
import { useStrikeFloors } from './useStrikeFloors'

// Настройка новой заявки Bot Buy: подарок, где покупать, сколько платить, сколько работать
const RUNS = [['1H', 1], ['24H', 24], ['7D', 168], ['∞', 0]]
const ERRORS = { limit: 'Up to 10 orders at once', amount: 'Check the price',
  expired: 'Close Overwatch and open it again', slow_down: 'Too many tries, wait a minute',
  no_chat: 'Open the bot chat, press Start and try again' }

let colsCache = null

export default function StrikeNew({ data, onDone }) {
  const [cols, setCols] = useState(colsCache || [])
  const [collection, setCollection] = useState('')
  const [models, setModels] = useState([])
  const [backdrops, setBackdrops] = useState([])
  const [allMarkets, setAllMarkets] = useState(true)
  const [markets, setMarkets] = useState(data.markets)
  const [rule, setRule] = useState('max')             // 'max' | 'floor'
  const [price, setPrice] = useState('')
  const [under, setUnder] = useState('10')
  const [qty, setQty] = useState(1)
  const [hours, setHours] = useState(0)
  const [chain, setChain] = useState(true)            // подарки в блокчейне тоже
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const rid = useRef(null)                            // номер запроса: повтор не создаст вторую заявку

  useEffect(() => {
    if (colsCache) return
    fetchCollections().then(c => { colsCache = c; setCols(c) }).catch(() => {})
  }, [])

  const { floors, allBackdrops, maxTon, reset } = useStrikeFloors({
    collection, models, backdrops,
    maxOf: colFloor => (rule === 'max' ? parseFloat(price.replace(',', '.')) || 0
      : (colFloor || 0) * (100 - (parseFloat(under) || 0)) / 100),
  })
  const pickCollection = c => { setCollection(c); setModels([]); setBackdrops([]); reset() }
  // доставка у площадок разная — считаем по самой дорогой из выбранных
  const chosen = allMarkets ? data.markets : markets
  const fee = Math.max(0, ...chosen.map(m => data.fees?.[m] ?? data.delivery_fee))
  const maxNano = Math.round(maxTon * NANO)
  const ready = collection && maxNano > 0 && (allMarkets || markets.length)
  const arm = async () => {
    if (!ready || busy) return
    setBusy(true); setErr('')
    try {
      const strike = {
        collection, models, backdrops, qty, hours,
        markets: allMarkets ? data.markets : markets,
        max_price: rule === 'max' ? maxNano : 1_000_000 * NANO,
        under_pct: rule === 'floor' ? parseFloat(under) || 0 : 0,
        skip_chain: !chain,
      }
      await strikeAdd({ ...strike, rid: requestId(rid, JSON.stringify(strike)) })
      onDone()
    } catch (e) {
      setErr(ERRORS[e.code] || 'Could not start. Try again.')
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
            <BackdropPick all={allBackdrops} value={backdrops} onChange={setBackdrops} />
          </>
        )}
      </div>

      <MarketPick live={data.markets} all={allMarkets} setAll={setAllMarkets} value={markets} onChange={setMarkets} />

      <ChainPick value={chain} onChange={setChain} wallet={data.wallet} />

      <PayRule rule={rule} setRule={setRule} price={price} setPrice={setPrice} under={under} setUnder={setUnder}
        qty={qty} setQty={setQty} maxTon={maxTon} floors={floors} />

      {floors.fits > 0 && (
        <div className="stk-card amber">
          <div className="stk-row"><i className="stk-dot on" style={{ background: '#ffb547' }} />
            <b style={{ flex: 1, fontSize: 13 }}>{floors.fits} {floors.fits === 1 ? 'lot fits' : 'lots fit'} your rule right now</b></div>
          <span className="stk-dim">Bot Buy catches new listings. These are already on sale, open Search to buy them now.</span>
        </div>
      )}

      <div className="stk-card">
        <span className="stk-label">FOR HOW LONG</span>
        <div className="stk-seg">
          {RUNS.map(([t, h]) => <button key={t} className={hours === h ? 'on' : ''} onClick={() => setHours(h)}>{t}</button>)}
        </div>
      </div>

      <StrikeTotal qty={qty} maxNano={maxNano} fee={fee} balance={data.balance} />

      {err && <p className="stk-note warn">{err}</p>}
      <button className="stk-arm" disabled={!ready || busy} onClick={arm}><Bolt size={18} color="#0b0716" />{busy ? 'STARTING…' : 'START BOT BUY'}</button>
    </>
  )
}
