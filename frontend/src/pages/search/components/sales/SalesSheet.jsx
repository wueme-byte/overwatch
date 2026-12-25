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
import { SalesLoading, TermLine } from './SalesLoading'
import { DAY, PERIODS, ago, money, startPeriod, summary, timesSold, within } from './salesMath'
import './sales.css'

// История продаж (25.12.2026, просьба владельца): прежде чем купить лот, трейдер смотрит, за сколько такие
// правда уходили. Открывается с карточки лота (значок у цены) и из сообщения бота («История продаж»).
const FEW = 5               // продаж меньше — «обычной цены» ещё нет
const WAIT_MS = 20000       // дольше маркеты не ждём: показываем, что нашли
const FOUND_MS = 1500       // «43 sales found ✓» перед итогом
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

  // { sales, now, more — ещё едут, failed, found — только что досчитали: показать «✓» }
  const data = loaded[scope], done = !!data && !data.more
  useEffect(() => {
    if (done) return
    let alive = true
    const what = { collection, model: scope !== 'bg' && item.model, backdrop: scope !== 'model' && bg }
    const put = got => setLoaded(prev => ({ ...prev, [scope]: got }))
    loadSales(what, got => {
      if (!alive) return false
      put(got)
      if (got.found) setTimeout(() => setLoaded(prev => ({ ...prev, [scope]: prev[scope] && { ...prev[scope], found: false } })), FOUND_MS)
      return true
    })
    return () => { alive = false }
  }, [done, scope, collection, item.model, bg])

  const all = data?.sales?.length || (done && !data.failed) ? data.sales : null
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

        {!all && !done && <SalesLoading />}
        {!all && done && <div className="sh-none">{tx.error}<button onClick={() => setLoaded(p => ({ ...p, [scope]: undefined }))}>{tx.retry}</button></div>}
        {all && (
          <>
            {data.more && <TermLine text="Loading more..." />}
            {data.found && <TermLine text={`${sales.length} sales found`} done />}
            {sum && !data.more && !data.found && <p className="sh-say"><b className={sum.higher * 2 >= sum.total ? 'good' : ''}>{tx.verdict(sum.higher, sum.total)}</b></p>}
            {sum && <SalesChart sales={sales} price={price} from={data.now - days * DAY} now={data.now} picked={picked} onPick={setPicked} />}
            {all.length > 0 && (
              <div className="sh-row">
                <span className="sh-facts">{sum && <>{sum.total >= FEW && <>{tx.typical} <b>{money(sum.typical)}</b> · </>}{sum.pace[1] ? tx.pace[sum.pace[0]](sum.pace[1]) : tx.pace.rare}</>}</span>
                <span className="sh-days">
                  {PERIODS.map(d => <button key={d} aria-pressed={days === d} onClick={() => { setChosen(d); setPicked(null) }}>{tx.period(d)}</button>)}
                </span>
              </div>
            )}
            {!sum && !data.more && <div className="sh-none">{tx.empty}</div>}
            <SalesList {...{ sales: picked ? [picked, ...sales.filter(s => s !== picked)] : sales, picked, price, gift, times, when, tx, scope }} />
          </>
        )}
      </div>
    </div>
  )
}

// Спрашиваем сервер, пока маркеты не ответили все (или вышло время). show(…) → false — окно закрыли, хватит.
async function loadSales(what, show) {
  const until = Date.now() + WAIT_MS
  let items = []                    // связь моргнула — уже показанное остаётся
  for (let n = 0; ; n++) {
    let got
    try {
      got = await fetchSales({ ...what, wait: n ? 2 : 1.5, again: n > 0 })
    } catch {
      got = { items, failed: true }
    }
    items = got.items
    const late = Date.now() > until
    const more = !!got.more && !late
    const failed = !!got.failed || (!!got.more && late)
    if (!show({ sales: items, now: Date.now() / 1000, more, failed, found: n > 0 && !more && items.length > 0 }) || !more) return
    await new Promise(r => setTimeout(r, 700))
  }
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
