import { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { strikeList } from '../../api/strike'
import { gram } from '../../api/vault'
import { isAppActive } from '../../lib/appActive'
import LiveEye from './strike/eye/LiveEye'
import { isWaiting, isWorking, justBought, wanted } from './strike/orders'
import StrikeList from './strike/StrikeList'
import StrikeNew from './strike/StrikeNew'
import './strike.css'
import useBackButton from '../../hooks/useBackButton'
import { INNER } from '../../lib/backStack'

const StrikeWallet = lazy(() => import('./strike/StrikeWallet'))      // с ним едет TON Connect — экран его не ждёт

/* Bot Buy (в коде — прежний Strike; до 26.12 назывался AUTOBUY) — автовыкуп (21.12.2026). Единственный инструмент,
   который тратит деньги. Сверху живой глаз (strike/eye/): работает — смотрит на рынок и превращается в подарки из заявок,
   нечего искать — поглядывает по сторонам. «Got it» — только после настоящей покупки.
   Два вида: заявки человека (куплено x/y, последние выстрелы) и настройка новой: подарок, модели, фоны, где покупать,
   правило цены, сколько штук, срок работы, итог «заплатишь не больше» и хватает ли Vault.
   Нет денег (27.12.2026): вместо формы — три шага, пополнение прямо здесь (strike/StrikeWallet.jsx).
   Покупает кассир (vault/cashier.py + strike/engine.py); здесь — только заявки. */
const POLL_MS = 10_000

const load = () => strikeList().then(d => ({ ...d, at: Date.now() }))
const priceOf = s => (s.under_pct ? `${s.under_pct}% under floor` : `up to ${gram(s.max_price)}`)

/** Две строки под глазом: что он сейчас делает. */
function say({ data, form, got, count, bought, waiting }) {
  if (data.paused) return ['> one moment', 'Nothing is being bought right now']
  if (got && bought) return ['> got it', `${bought.gift} for ${gram(bought.price)}`]
  if (!count && waiting) return ['> waiting for GRAM', 'Top up and I start buying']
  if (!count) return ['> looking around', data.strikes.length ? 'No order is working' : 'Add an order and it starts buying']
  const order = form && [...data.strikes].reverse().find(s => s.collection === form && isWorking(s, data.at))      // findLast нет до iOS 15.4
  return order ? ['> looking for', `${form}, ${priceOf(order)}`] : ['> watching the market', 'New listings, every second']
}

export default function StrikeScreen({ onClose }) {
  const [data, setData] = useState(null)       // ответ кассира и время, когда он пришёл (at)
  const [view, setView] = useState('list')     // 'list' | 'new'
  const [error, setError] = useState('')
  const [{ form, got }, setForm] = useState({ form: null, got: false })      // во что превратился глаз
  const [skip, setSkip] = useState(false)      // «сначала заявка, пополню потом»
  const [top, setTop] = useState(null)         // пополнение: { base — сколько было в Vault, need — сколько не хватает, open }
  const eye = useRef(null)

  const reload = () => load().then(d => { setData(d); setError('') }).catch(e => setError(e.status === 403 ? 'closed' : 'offline'))
  useEffect(() => {
    reload()
    const timer = setInterval(() => { if (isAppActive()) load().then(setData).catch(() => {}) }, POLL_MS)      // купил — покажем сразу
    return () => clearInterval(timer)
  }, [])

  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const go = v => { setView(v); setSkip(false); setTop(null) }
  const back = view === 'new' ? () => go('list') : onClose
  useBackButton(back, INNER)

  const topUp = need => setTop({ base: data.balance, need, open: true })
  const funded = !!data && !!top && data.balance > top.base                // деньги дошли: шторка закрывается, форма открывается
  if (funded && top.open) setTop({ ...top, open: false })                   // иначе шторка вернулась бы сама, когда деньги потратятся
  const steps = !!data && view === 'new' && data.balance <= 0 && !skip
  const waiting = data ? data.strikes.filter(s => isWaiting(s, data)) : []
  const looking = data ? wanted(data.strikes.filter(s => !waiting.includes(s)), data.at) : []
  const bought = data && justBought(data, data.at)
  // купленное показываем, даже если заявка на этом закончилась
  const shapes = bought && !looking.includes(bought.collection) ? [bought.collection, ...looking] : looking
  const [head, line] = data ? say({ data, form, got, count: shapes.length, bought, waiting: waiting.length }) : ['> waking up', '\u00a0']
  return createPortal(
    <div className="stk" role="dialog" aria-label="Bot Buy">
      <div className="stk-in">
        <div className="stk-head">
          <button className="stk-back" aria-label="Back" onClick={back}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><polyline points="15 18 9 12 15 6" /></svg>
          </button>
          <b className="stk-title">{view === 'new' ? 'NEW ORDER' : 'BOT BUY'}</b>
          {view === 'list' && data && <button className="stk-new" onClick={() => go('new')}>+ NEW</button>}
        </div>

        {(view === 'list' || steps) && !error && (
          <>
            <div className="stk-eye" onClick={() => eye.current.show(null)}>
              <LiveEye ref={eye} collections={shapes} off={!!data?.paused} won={bought?.collection} onForm={(f, g) => setForm({ form: f, got: g })} />
            </div>
            {!steps && <p className={`stk-say${got && bought ? ' hot' : ''}`}><b>{head}</b><span>{line}</span></p>}
          </>
        )}
        {error && <p className="stk-note">{error === 'closed' ? 'Bot Buy is not open for you yet.' : 'Bot Buy is offline. Try again in a minute.'}</p>}

        {data && view === 'list' && <StrikeList data={data} form={form} got={got} reload={reload} onNew={() => go('new')} onTopUp={topUp} onShow={c => eye.current?.show(c)} />}
        {data && view === 'new' && !steps && funded && (
          <div className="stk-got" role="status"><b>✓ GRAM received</b><em>VAULT {gram(data.balance)}</em></div>
        )}
        {data && (
          <Suspense fallback={null}>
            <StrikeWallet steps={steps} open={!!top?.open} need={top?.need} onOpen={() => topUp(null)}
              onClose={() => setTop(t => t && { ...t, open: false })} onSkip={() => setSkip(true)}
              onBalance={b => { if (b !== data.balance) load().then(setData).catch(() => {}) }} />
          </Suspense>
        )}
        {data && view === 'new' && !steps && <StrikeNew data={data} onTopUp={topUp} onDone={() => { reload(); go('list') }} />}
      </div>
    </div>,
    document.body,
  )
}
