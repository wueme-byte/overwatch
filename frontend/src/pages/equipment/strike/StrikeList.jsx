import { useState } from 'react'
import { strikeActive } from '../../../api/strike'
import { gram } from '../../../api/vault'
import { MiniGift } from './eye/LiveEye'
import { isDone, isEnded, isWorking } from './orders'

function left(ts, now) {
  const h = (ts * 1000 - now) / 3600e3
  if (h <= 0) return 'ENDED'
  if (h >= 48) return `${Math.round(h / 24)}D LEFT`
  return h >= 1 ? `${Math.round(h)}H LEFT` : `${Math.max(1, Math.round(h * 60))}M LEFT`
}

function statusOf({ done, ended, armed }, s, now) {
  if (done) return 'DONE'
  if (ended) return 'ENDED'
  if (s.active && s.confirm) return 'PRESS YES IN THE BOT CHAT'
  if (!armed) return 'PAUSED'
  return s.expires ? `WORKING · ${left(s.expires, now)}` : 'WORKING'
}

// Заявки человека: WORKING / PAUSED, куплено x/y и последние выстрелы HIT/MISS
export default function StrikeList({ data, form, got, reload, onNew, onShow }) {
  const [busy, setBusy] = useState(0)
  const [failed, setFailed] = useState(0)       // у какой заявки не переключилось
  const now = data.at                           // «сейчас» — когда пришёл ответ (чистая отрисовка)
  const toggle = async s => {
    setBusy(s.id); setFailed(0)
    // не вышло — говорим прямо: человек уверен, что поставил на паузу, а бот продолжил бы покупать
    try { await strikeActive(s.id, !s.active); await reload() } catch { setFailed(s.id) }
    setBusy(0)
  }
  if (!data.strikes.length) {
    return (
      <button className="stk-empty" onClick={onNew}>
        <b>+ Add your first order</b>
        <span>Pick a gift and a price. The bot buys it the second it is listed.</span>
      </button>
    )
  }
  return (
    <>
      <div className="stk-row stk-top"><span>YOUR ORDERS</span><span>VAULT {gram(data.balance)}</span></div>
      {[...data.strikes].reverse().map(s => {
        const done = isDone(s), ended = isEnded(s, now), armed = isWorking(s, now)
        const on = armed && form === s.collection
        return (
          <div key={s.id} className={`stk-card order${armed ? ' armed' : ''}${on ? (got ? ' hot' : ' on') : ''}`} onClick={() => armed && onShow(s.collection)}>
            <div className="stk-row">
              <MiniGift collection={s.collection} />
              <span style={{ flex: 1, minWidth: 0 }}>
                <b className="stk-name">{s.collection}</b>
                <span className="stk-dim">
                  {s.models.length ? s.models.join(', ') : 'Any model'} · {s.backdrops.length ? s.backdrops.join(', ') : 'Any backdrop'}{s.skip_chain ? ' · no on-chain' : ''}
                </span>
              </span>
              <span style={{ textAlign: 'right' }}>
                <b className="stk-price">{s.under_pct ? `−${s.under_pct}% floor` : `≤ ${gram(s.max_price)}`}</b>
                <span className="stk-mono">{s.bought} / {s.qty} BOUGHT</span>
              </span>
            </div>
            <div className="stk-row stk-mono">
              <i className={`stk-dot${armed ? ' on' : ''}`} />
              <span style={{ color: armed ? '#5dffa6' : '#a8a29a' }}>{statusOf({ done, ended, armed }, s, now)}</span>
              <span style={{ flex: 1 }} />
              {!done && !ended && (
                <button className="stk-link" disabled={busy === s.id} onClick={e => { e.stopPropagation(); toggle(s) }}>{s.active ? 'PAUSE' : 'RESUME'}</button>
              )}
            </div>
            {failed === s.id && (
              <p className="stk-note warn" role="alert">
                {s.active ? 'Not paused, it can still buy. Tap PAUSE again.' : 'Not resumed. Tap RESUME again.'}
              </p>
            )}
          </div>
        )
      })}
      {data.shots?.length > 0 && (
        <div className="stk-shots">
          <span className="stk-label">LAST TRIES</span>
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
