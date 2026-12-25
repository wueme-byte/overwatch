import { useEffect, useMemo, useRef, useState } from 'react'
import { fetchSales } from '../../../../api/sales'
import useSheetDrag from '../../../../hooks/useSheetDrag'
import { backdropCss } from '../../../../lib/backdropColors'
import { cfgLangOf } from '../../../equipment/cfgText'
import { searchText } from '../../../equipment/searchText'
import { initialLang } from '../../../equipment/toolInfo'
import { MarketBadge } from '../CardDecor'
import ModelIcon from '../ModelIcon'
import SalesChart from './SalesChart'
import { DAY, PERIODS, ago, money, startPeriod, summary, timesSold, within } from './salesMath'
import './sales.css'

// История продаж (25.12.2026, просьба владельца): прежде чем купить лот, трейдер смотрит, за сколько такие
// правда уходили. Открывается с карточки лота (значок у цены) и из сообщения бота («История продаж»).
const FEW = 5               // продаж меньше — «обычной цены» ещё нет
const giftUrl = (gift, n) => `https://t.me/nft/${gift.replace(/[^A-Za-z0-9]/g, '')}-${n}`

export default function SalesSheet({ item, collection, icons, onClose }) {
  const tx = searchText(cfgLangOf(initialLang())).sales
  const gift = item.name.split(' #')[0], bg = item.attributes?.Backdrop, price = Number(item.price_ton)
  const [scope, setScope] = useState('model')          // model | both | bg
  const [loaded, setLoaded] = useState({})             // охват → { sales, now } или { error }
  const [chosen, setChosen] = useState(null)           // период, если человек выбрал сам
  const [picked, setPicked] = useState(null)
  const sheetRef = useRef(null), veilRef = useRef(null)
  useSheetDrag(sheetRef, onClose, veilRef)

  const data = loaded[scope]
  useEffect(() => {
    if (data) return
    let alive = true
    fetchSales({ collection, model: scope !== 'bg' && item.model, backdrop: scope !== 'model' && bg })
      .then(sales => ({ sales, now: Date.now() / 1000 }), () => ({ error: true }))
      .then(got => { if (alive) setLoaded(prev => ({ ...prev, [scope]: got })) })
    return () => { alive = false }
  }, [data, scope, collection, item.model, bg])

  const all = data?.sales
  const days = chosen ?? (all ? startPeriod(all, data.now) : PERIODS[0])
  const sales = useMemo(() => (all ? within(all, days, data.now) : []), [all, days, data])
  const times = useMemo(() => timesSold(sales), [sales])
  const sum = sales.length ? summary(sales, price, data.now) : null
  const when = s => { const [unit, n] = ago(s.t, data.now); return tx.ago[unit](n) }

  const scopes = [['model', item.model], ...(bg ? [['both', `${item.model} + ${bg}`], ['bg', bg]] : [])]
  const pickScope = id => { setScope(id); setChosen(null); setPicked(null) }

  return (
    <div className="sh-wrap">
      <button ref={veilRef} className="sh-veil" aria-label="Close" onClick={onClose} />
      <div ref={sheetRef} className="sh-sheet" role="dialog" aria-label={tx.title}>
        <i className="sh-grab" aria-hidden="true" />
        <header className="sh-head">
          <ModelIcon name={item.model} size={46} icons={icons} />
          <span className="sh-name"><b>{tx.title}</b><small>{item.name}</small></span>
          <span className="sh-price"><small>{tx.lot}</small><b>{money(price)}</b></span>
        </header>

        <div className="sh-scopes">
          {scopes.map(([id, label]) => (
            <button key={id} aria-pressed={scope === id} onClick={() => pickScope(id)}>
              {id !== 'model' && <i style={{ background: backdropCss(bg) }} />}{label}
            </button>
          ))}
        </div>

        {!data && <div className="sh-wait" aria-busy="true" />}
        {data?.error && <div className="sh-none">{tx.error}<button onClick={() => setLoaded(p => ({ ...p, [scope]: undefined }))}>{tx.retry}</button></div>}
        {all && (
          <>
            {sum && <p className="sh-say"><b className={sum.higher * 2 >= sum.total ? 'good' : ''}>{tx.verdict(sum.higher, sum.total)}</b></p>}
            {sum && <SalesChart sales={sales} price={price} from={data.now - days * DAY} now={data.now} picked={picked} onPick={setPicked} />}
            {all.length > 0 && (
              <div className="sh-row">
                <span className="sh-facts">{sum && <>{sum.total >= FEW && <>{tx.typical} <b>{money(sum.typical)}</b> · </>}{sum.pace[1] ? tx.pace[sum.pace[0]](sum.pace[1]) : tx.pace.rare}</>}</span>
                <span className="sh-days">
                  {PERIODS.map(d => <button key={d} aria-pressed={days === d} onClick={() => { setChosen(d); setPicked(null) }}>{tx.period(d)}</button>)}
                </span>
              </div>
            )}
            {!sum && <div className="sh-none">{tx.empty}</div>}
            <SalesList {...{ sales: picked ? [picked, ...sales.filter(s => s !== picked)] : sales, picked, price, gift, times, when, tx, scope }} />
          </>
        )}
      </div>
    </div>
  )
}

function SalesList({ sales, picked, price, gift, times, when, tx, scope }) {
  return (
    <ul className="sh-list">
      {sales.map(s => {
        const diff = Math.round((s.p / price - 1) * 100)
        return (
          <li key={`${s.n}-${s.t}`} className={s === picked ? 'on' : ''}>
            <a href={giftUrl(gift, s.n)}>
              <time>{when(s)}</time>
              <span className="sh-gift">
                <b>#{s.n}{times[s.n] > 1 && <em>{tx.again(times[s.n])}</em>}</b>
                <small>{s.bg && <i style={{ background: backdropCss(s.bg) }} />}{(scope === 'bg' ? s.model : s.bg) || '—'}</small>
              </span>
              <MarketBadge name={s.m} />
              <span className="sh-sum"><b>{money(s.p)}</b><small className={diff > 0 ? 'good' : ''}>{diff > 0 ? '+' : diff < 0 ? '−' : ''}{Math.abs(diff)}%</small></span>
            </a>
          </li>
        )
      })}
    </ul>
  )
}
