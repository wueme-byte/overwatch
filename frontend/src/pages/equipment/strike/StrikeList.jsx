import { useState } from 'react'
import { strikeActive, strikeDelete } from '../../../api/strike'
import { gram } from '../../../api/vault'
import ConfirmDelete from '../ConfirmDelete'
import { MiniGift } from './eye/LiveEye'
import { isDone, isEnded, isWaiting, isWorking, lackingFor } from './orders'

function left(ts, now) {
  const h = (ts * 1000 - now) / 3600e3
  if (h <= 0) return 'ENDED'
  if (h >= 48) return `${Math.round(h / 24)}D LEFT`
  return h >= 1 ? `${Math.round(h)}H LEFT` : `${Math.max(1, Math.round(h * 60))}M LEFT`
}

function statusOf({ done, ended, armed, waiting }, s, now) {
  if (done) return 'DONE'
  if (ended) return 'ENDED'
  if (s.active && s.confirm) return 'PRESS YES IN THE BOT CHAT'
  if (!armed) return 'PAUSED'
  if (waiting) return 'WAITING FOR GRAM'
  return s.expires ? `WORKING · ${left(s.expires, now)}` : 'WORKING'
}

const TOOL = { short: 'bot buy', name: 'Bot Buy', color: '#a78bfa' }
const ASK = {
  open: { title: 'Delete this order?', keep: 'Keep it', note: 'The bot stops buying for it. Your GRAM stays in your Vault.' },
  over: { title: 'Delete this order?', keep: 'Keep it', note: 'It leaves your list. The gifts it bought stay yours.' },
}

// Заявки человека: WORKING / PAUSED, куплено x/y и последние выстрелы HIT/MISS
export default function StrikeList({ data, form, got, reload, onNew, onTopUp, onShow }) {
  const [busy, setBusy] = useState(0)
  const [failed, setFailed] = useState(null)    // у какой заявки что не вышло: { id, what: 'toggle' | 'delete' }
  const [asking, setAsking] = useState(null)    // какую заявку удаляем — ждём «да»
  const now = data.at                           // «сейчас» — когда пришёл ответ (чистая отрисовка)
  const toggle = async s => {
    setBusy(s.id); setFailed(null)
    // не вышло — говорим прямо: человек уверен, что поставил на паузу, а бот продолжил бы покупать
    try { await strikeActive(s.id, !s.active); await reload() } catch { setFailed({ id: s.id, what: 'toggle' }) }
    setBusy(0)
  }
  const remove = async s => {
    setAsking(null); setBusy(s.id); setFailed(null)
    try { await strikeDelete(s.id); await reload() } catch { setFailed({ id: s.id, what: 'delete' }) }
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
        const done = isDone(s), ended = isEnded(s, now), waiting = isWaiting(s, data), armed = isWorking(s, now)
        const need = waiting ? lackingFor(s, data) : null
        const on = armed && !waiting && form === s.collection
        return (
          <div key={s.id} className={`stk-card order${waiting ? ' waiting' : armed ? ' armed' : ''}${on ? (got ? ' hot' : ' on') : ''}`} onClick={() => armed && !waiting && onShow(s.collection)}>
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
              <i className={`stk-dot${waiting ? ' wait' : armed ? ' on' : ''}`} />
              <span style={{ color: waiting ? '#ffb547' : armed ? '#5dffa6' : '#a8a29a' }}>{statusOf({ done, ended, armed, waiting }, s, now)}</span>
              <span style={{ flex: 1 }} />
              {!done && !ended && (
                <button className="stk-link" disabled={busy === s.id} onClick={e => { e.stopPropagation(); toggle(s) }}>{s.active ? 'PAUSE' : 'RESUME'}</button>
              )}
              <button className="stk-link del" disabled={busy === s.id} onClick={e => { e.stopPropagation(); setAsking(s) }}>DELETE</button>
            </div>
            {waiting && <button className="stk-top-up" onClick={() => onTopUp(need)}>TOP UP{need ? ` ${gram(need)} GRAM` : ''}</button>}
            {failed?.id === s.id && (
              <p className="stk-note warn" role="alert">
                {failed.what === 'delete' ? 'Not deleted. Tap DELETE again.' : s.active ? 'Not paused, it can still buy. Tap PAUSE again.' : 'Not resumed. Tap RESUME again.'}
              </p>
            )}
          </div>
        )
      })}
      {asking && (
        <ConfirmDelete tool={TOOL} icon={<MiniGift collection={asking.collection} />} collection={asking.collection} text={isDone(asking) || isEnded(asking, now) ? ASK.over : ASK.open}
          onCancel={() => setAsking(null)} onConfirm={() => remove(asking)} />
      )}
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
