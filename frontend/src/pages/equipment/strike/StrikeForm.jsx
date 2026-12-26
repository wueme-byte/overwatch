import { gram } from '../../../api/vault'
import { AUTOBUY_MARKETS } from '../../../lib/markets'
import Bolt from './Bolt'
import { lacking } from './orders'

// Части настройки Bot Buy: где покупать, сколько платить, итог

// Площадки: работающие приходят с сервера (live), остальные — «скоро»

const pct = (a, b) => (b ? ((a - b) / b) * 100 : null)

export function MarketPick({ live: liveMarkets, all: allMarkets, setAll: setAllMarkets, value: markets, onChange: setMarkets }) {
  return (
    <div className="stk-card">
      <div className="stk-row"><span className="stk-label">WHERE TO BUY</span><span className="stk-mono" style={{ color: '#34e07a' }}>CHEAPEST FIRST</span></div>
      <button className={`stk-all${allMarkets ? ' on' : ''}`} onClick={() => setAllMarkets(a => !a)}>
        <Bolt /><b>All markets</b><i>{allMarkets ? '✓' : ''}</i>
      </button>
      <div className="stk-chips">
        {AUTOBUY_MARKETS.map(([id, name]) => {
          const live = liveMarkets.includes(id)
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
  )
}

function VsFloor({ value, of }) {
  if (value == null) return null
  return <span className={`stk-hint${value > 0 ? ' bad' : ''}`}>{value > 0 ? '+' : ''}{value.toFixed(1)}% vs {of}</span>
}

export function PayRule({ rule, setRule, price, setPrice, under, setUnder, qty, setQty, maxTon, floors }) {
  return (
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
          <VsFloor value={pct(maxTon, floors.model)} of="model floor" />
          {rule === 'max' && <VsFloor value={pct(maxTon, floors.col)} of="floor" />}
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
  )
}

// хватает ли Vault на все покупки
function Enough({ set, qty }) {
  if (!set) return 'set a price'
  return <>enough for <b className="g">{qty} {qty === 1 ? 'gift' : 'gifts'}</b></>
}

// подарок в блокчейне приходит на кошелёк, а не в Telegram: берём, пока человек сам не выключит (26.12.2026)
export function ChainPick({ value: chain, onChange, wallet }) {
  return (
    <div className="stk-card">
      <span className="stk-label">ON-CHAIN GIFTS</span>
      <button className={`stk-all${chain ? ' on' : ''}`} role="checkbox" aria-checked={chain} onClick={() => onChange(c => !c)}>
        <b>Buy on-chain gifts too</b><i>{chain ? '✓' : ''}</i>
      </button>
      {chain
        ? <span className="stk-dim">They go to your TON wallet{wallet === false ? ', connect it in Vault' : ''}. The rest come to your Telegram.</span>
        : <span className="stk-dim">Only gifts that come straight to your Telegram.</span>}
    </div>
  )
}

// что уже продаётся под правило: самая низкая цена на каждом маркете. Бот первым делом берёт самый дешёвый (26.12.2026)
export function OnSaleNow({ fits, best, chosen }) {
  if (fits == null) return null
  const prices = Object.entries(best || {})
  const where = prices.map(([m]) => m).filter(m => chosen.includes(m.toLowerCase()))
  return (
    <div className="stk-card amber">
      <span className="stk-label">CHEAPEST NOW</span>
      {prices.length > 0 && (
        <div className="stk-chips">
          {prices.map(([m, p]) => <span key={m} className={`stk-chip${chosen.includes(m.toLowerCase()) ? ' on' : ''}`}>{m}<b>{Number(p).toFixed(2)}</b></span>)}
        </div>
      )}
      <span className="stk-dim">
        {where.length ? `Bot Buy takes the cheapest one on ${where.join(' or ')} right away.` : 'Nothing to buy yet. Bot Buy takes the first one that fits.'}
      </span>
    </div>
  )
}

export function StrikeTotal({ qty, maxNano, fee, balance, onTopUp }) {
  const total = (maxNano + fee) * qty
  const covers = maxNano > 0 ? Math.floor(balance / (maxNano + fee)) : 0
  return (
    <div className="stk-sum">
      <div><span>{qty} × ({maxNano ? gram(maxNano) : '—'} + {gram(fee)} delivery)</span><span>{maxNano ? gram(total) : '—'}</span></div>
      <div className="strong"><span>You pay at most</span><span>{maxNano ? `${gram(total)} GRAM` : '—'}</span></div>
      {maxNano > 0 && covers < qty ? <Lacking balance={balance} need={lacking(total, balance)} covers={covers} qty={qty} onTopUp={onTopUp} /> : (
        <div className={`stk-ammo${covers >= qty ? ' ok' : ''}`}>
          <Bolt size={14} color={covers >= qty ? '#34e07a' : '#ffb547'} />
          <span>Vault <b>{gram(balance)}</b> — <Enough set={maxNano > 0} qty={qty} /></span>
        </div>
      )}
    </div>
  )
}

// денег не хватает: сколько есть, сколько добавить и кнопка сразу на эту сумму (27.12.2026)
function Lacking({ balance, need, covers, qty, onTopUp }) {
  return (
    <section className="stk-need">
      <p>In your Vault<b>{gram(balance)}{covers > 0 ? `, enough for ${covers} of ${qty}` : ''}</b></p>
      <p className="big">You need<b>{gram(need)} GRAM more</b></p>
      <button className="stk-top-up" onClick={() => onTopUp(need)}>TOP UP {gram(need)} GRAM</button>
    </section>
  )
}
