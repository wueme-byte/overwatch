import { useState } from 'react'
import { strikeActive } from '../../../api/strike'
import { gram } from '../../../api/vault'
import Bolt from './Bolt'

function left(ts, now) {
  if (!ts) return '∞'
  const h = (ts * 1000 - now) / 3600e3
  if (h <= 0) return 'ENDED'
  if (h >= 48) return `${Math.round(h / 24)}D LEFT`
  return h >= 1 ? `${Math.round(h)}H LEFT` : `${Math.max(1, Math.round(h * 60))}M LEFT`
}

function statusOf({ done, ended, armed }, s, now) {
  if (done) return 'DONE'
  if (ended) return 'ENDED'
  return armed ? `ARMED · ${left(s.expires, now)}` : 'PAUSED'
}

// Заявки человека: ARMED / PAUSED, куплено x/y и последние выстрелы HIT/MISS
export default function StrikeList({ data, reload, onNew }) {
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
              <span style={{ color: armed ? '#a78bfa' : '#8a93a3' }}>{statusOf({ done, ended, armed }, s, now)}</span>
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
