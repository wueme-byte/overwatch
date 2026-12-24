import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import '@fontsource/chakra-petch/latin-700.css'
import '@fontsource/jetbrains-mono/latin-500.css'
import '@fontsource/jetbrains-mono/latin-700.css'
import '@fontsource/jetbrains-mono/cyrillic-500.css'
import '@fontsource/jetbrains-mono/cyrillic-700.css'
import { fetchStatus } from '../../api/status'
import { TOOLS } from '../equipment/tools'
import useLockPage from '../../hooks/useLockPage'
import './status.css'
import { isAppActive } from '../../lib/appActive'
import useBackButton from '../../hooks/useBackButton'
import { SCREEN as BACK } from '../../lib/backStack'

// Экран состояния сервера — «Пульт» (макет 13.12.2026). Видит только владелец: кнопка «i»
// на главной есть только у него, а сервер (routes/status.py) проверяет подпись Telegram.
// Обновляется сам раз в EVERY мс. Подписи по-русски: экран только для владельца.
const EVERY = 5000
const COPY_OK = 5 * 60, COPY_WARN = 10 * 60          // возраст полной копии: зелёный / жёлтый / красный
const TOOL = Object.fromEntries(TOOLS.map(t => [t.id, t]))

function ago(s) {
  if (s == null) return '—'
  if (s < 60) return `${s} с`
  return s < 3600 ? `${Math.floor(s / 60)} мин` : `${Math.floor(s / 3600)} ч`
}
const pct = (a, b) => b ? `${Math.round(100 * a / b)}%` : '—'
function plural(n) {
  if (n % 10 === 1 && n % 100 !== 11) return 'предупреждение'
  return [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? 'предупреждения' : 'предупреждений'
}
const num = n => Number(n || 0).toLocaleString('ru-RU')
const people = n => [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? 'человека' : 'человек'
function level(age) {
  if (age == null || age > COPY_WARN) return 'bad'
  return age <= COPY_OK ? 'ok' : 'warn'
}
// экран, на котором человек сейчас (presence.py): «search · Hoarse Horses» → «Search · Hoarse Horses»
const SCREEN = { home: 'главная', portfolio: 'Portfolio', search: 'Search', equipment: 'Equipment', themes: 'Themes', status: 'пульт', app: 'приложение' }
const screenRu = w => { const [s, ...rest] = String(w || 'app').split(' · '); return [SCREEN[s] || s, ...rest].join(' · ') }

export default function Status() {
  useLockPage()
  const navigate = useNavigate()
  useBackButton(() => navigate('/'), BACK)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let alive = true, timer
    // свёрнуто или скрыто — не спрашиваем (lib/appActive.js), просто ждём следующий ход
    const load = () => (isAppActive() ? fetchStatus() : Promise.resolve(null))
      .then(d => { if (alive && d) { setData(d); setError(null) } })
      .catch(e => { if (alive) setError(e.status === 403 ? 'Только для владельца' : 'Сервер не ответил') })
      .finally(() => { if (alive) timer = setTimeout(load, EVERY) })
    load()
    return () => { alive = false; clearTimeout(timer) }
  }, [])

  const time = data ? new Date(data.at * 1000).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : ''

  return (
    <div className="st-page">
      <div className="st-head">
        <button className="st-back" aria-label="Назад" onClick={() => navigate('/')}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
        </button>
        <div className="st-title">SERVER</div>
        <div className={`st-live ${error ? 'off' : ''}`}><span />{error ? 'НЕТ СВЯЗИ' : `LIVE · ${time}`}</div>
      </div>

      {error && !data && <div className="st-card st-msg">{error}</div>}
      {data && <Body d={data} />}
    </div>
  )
}

// насколько полоска копии заполнена, %: на потоке — всегда полная
function freshness(w) {
  if (w.live) return 100
  if (w.copy_age == null) return 4
  return Math.max(4, 100 - 100 * w.copy_age / (2 * COPY_WARN))
}

function personName(u) {
  if (u.me) return 'ты'
  return u.username ? `@${u.username}` : u.name || 'без имени'
}

function Body({ d }) {
  const b = d.budget, L = b.limit
  const x = v => `${(100 * v / L).toFixed(1)}%`
  const ev = d.events
  return (
    <div className="st-body">
      {d.warnings.length > 0 && (
        <div className="st-warn">
          <b>! {d.warnings.length} {plural(d.warnings.length)}</b>
          {d.warnings.map(w => <div key={w}>{w}</div>)}
        </div>
      )}

      {/* 15.12: кто сейчас в Overwatch (приложение отмечается раз в ~30 с) и все инструменты людей */}
      {d.people && <People p={d.people} />}
      {d.overwatches && <Overwatches o={d.overwatches} />}

      <section className="st-card st-budget">
        <div className="st-row">
          <span className="st-label">ЛИМИТ GETGEMS · 5 МИН</span>
          <span className={`st-mono ${b.e429_hour ? 'bad' : 'dim'}`}>429: {b.e429_hour} за час</span>
        </div>
        <div className="st-big">
          <b>{b.used}</b><span>/ {L}</span>
          <em className={b.people_free < 100 ? 'bad' : 'ok'}>людям свободно {b.people_free}</em>
        </div>
        <div className="st-bar">
          <i className="bg" style={{ left: 0, width: x(b.bg) }} />
          <i className="watch" style={{ left: x(b.bg), width: x(b.watch) }} />
          <i className="user" style={{ left: x(b.bg + b.watch), width: x(b.user) }} />
          <i className="strike" style={{ left: x(b.bg + b.watch + b.user), width: x(b.strike || 0) }} />
          {Object.values(b.caps).map(c => <u key={c} style={{ left: x(c) }} />)}
        </div>
        <div className="st-ticks">{Object.values(b.caps).map(c => <span key={c} style={{ left: x(c) }}>{c}</span>)}</div>
        <div className="st-legend">
          <span><i className="bg" />фон {b.bg}</span>
          <span><i className="watch" />слежка {b.watch}</span>
          <span><i className="user" />люди {b.user}</span>
          {b.strike > 0 && <span><i className="strike" />autobuy {b.strike}</span>}
        </div>
      </section>

      {/* 24.12: новая схема — коллекции правит поток изменений, а не полные перекачки (mirror.py) */}
      {d.mirror && <Mirror m={d.mirror} total={new Set(d.watches.map(w => w.collection)).size} />}

      <section className="st-card">
        <div className="st-row">
          <span className="st-label">СЛЕЖКИ · {d.watches.length}</span>
          <span className="st-mono dim">копия · проверка</span>
        </div>
        {d.watches.length === 0 && <div className="st-mono dim">включённых слежек нет</div>}
        {d.watches.map(w => {
          const t = TOOL[w.tool] || { name: w.tool, color: '#a78bfa' }
          const lv = w.live ? 'ok' : level(w.copy_age)      // на потоке возраст копии не важен
          const fresh = freshness(w)
          return (
            <div className="st-watch" key={w.id}>
              <span className="st-tool" style={{ color: t.color }}>{t.name.toUpperCase()}</span>
              <span className="st-col">
                <span>{w.collection}</span>
                <i><i className={lv} style={{ width: `${fresh}%` }} /></i>
              </span>
              <span className={`st-mono ${lv === 'ok' ? 'dim' : lv}`}>{w.live ? 'поток' : ago(w.copy_age)} · {ago(w.checked_age)}</span>
            </div>
          )
        })}
      </section>

      <div className="st-pair">
        <section className="st-card st-small">
          <span className="st-label">ГРУЗИТСЯ</span>
          {d.loading.length === 0 ? <span className="st-mono dim">ничего</span> : d.loading.slice(0, 3).map(l => (
            <span key={l.collection} className="st-line">{l.collection} <em className="st-mono dim">{ago(l.secs)}</em></span>
          ))}
        </section>
        <section className="st-card st-small">
          <span className="st-label">ЛЕНТА GETGEMS</span>
          <span className="st-line">{num(ev.events)} событий</span>
          <span className="st-mono dim">отстаёт {ago(ev.lag)}</span>
          {ev.changes ? (
            <span className="st-mono ok">полнота {pct(ev.changes_seen, ev.changes)} · точность {pct(ev.puts_confirmed, ev.puts_checked)}</span>
          ) : <span className="st-mono warn">полнота: ждём данных</span>}
        </section>
      </div>

      {/* 15.12: Portals Partner API — ключ, лента, запросы за сегодня */}
      {d.portals && (
        <section className="st-card st-small">
          <span className="st-label">PORTALS · API</span>
          <span className={`st-mono ${d.portals.denied ? 'bad' : 'ok'}`}>{d.portals.denied ? `ключ не пускает: ${d.portals.denied}` : 'ключ работает'}</span>
          <span className={`st-mono ${d.portals.feed_lag == null || d.portals.feed_lag > 60 ? 'warn' : 'dim'}`}>лента: отстаёт {ago(d.portals.feed_lag)}</span>
          <span className={`st-mono ${d.portals.e429 > 0.02 * d.portals.requests ? 'warn' : 'dim'}`}>сегодня запросов {num(d.portals.requests)} ({pct(d.portals.requests, d.portals.limit_day)} лимита){d.portals.e429 ? ` · 429: ${d.portals.e429}` : ''}</span>
        </section>
      )}

      {/* п.13: разбор чужих страниц за сегодня — t.me, Fragment, маркет Telegram (parsehealth.py) */}
      {d.parsing && Object.keys(d.parsing).length > 0 && (
        <section className="st-card st-small">
          <span className="st-label">РАЗБОР СТРАНИЦ · СЕГОДНЯ</span>
          {Object.entries(d.parsing).map(([kind, s]) => (
            <span key={kind} className={`st-mono ${s.bad >= 5 && s.bad / (s.ok + s.bad) >= 0.3 ? 'warn' : 'dim'}`}>
              {kind}: ✓ {s.ok} · ✕ {s.bad}
            </span>
          ))}
        </section>
      )}

      {/* 24.12: польза инструментов — сколько прислал и сколько из этого открыли */}
      {Object.keys(d.tools_week || {}).length > 0 && (
        <section className="st-card st-small">
          <span className="st-label">ПОЛЬЗА ИНСТРУМЕНТОВ · 7 ДНЕЙ</span>
          {Object.entries(d.tools_week).sort((a, b) => b[1].sent - a[1].sent).map(([id, s]) => (
            <span key={id} className="st-mono dim">
              <span style={{ color: TOOL[id]?.color }}>{id === '?' ? 'удалённые слежки' : (TOOL[id]?.name || id).toUpperCase()}</span>
              {` прислал ${num(s.sent)} · открыли ${num(s.opened)}`}
            </span>
          ))}
        </section>
      )}

      {/* 14.12: переходы к покупке — сколько людей мы привели на маркеты (clicks.py) */}
      {d.clicks && (
        <section className="st-card st-small">
          <span className="st-label">ПЕРЕХОДЫ К ПОКУПКЕ</span>
          {[['сегодня', d.clicks.today], ['7 дней', d.clicks.week], ['всего', d.clicks.all]].map(([label, c]) => (
            <span key={label} className="st-mono dim">
              {label}: {c.total} · людей {c.people}
              {Object.keys(c.by_market).length > 0 && ' · ' + Object.entries(c.by_market).map(([m, n]) => `${m} ${n}`).join(', ')}
            </span>
          ))}
        </section>
      )}

      <div className="st-foot st-mono dim">
        <span>api {d.system.api_mb} МБ</span>
        <span>watcher {d.system.watcher_mb} МБ</span>
        <span>сервер {d.system.host_used_mb}/{d.system.host_total_mb}</span>
        <span>Telegram {d.system.telegram ? '✓' : '✕'}</span>
      </div>
    </div>
  )
}

function Mirror({ m, total }) {
  return (
    <section className="st-card">
      <div className="st-row">
        <span className="st-label">ПОТОК GETGEMS</span>
        <span className={`st-mono ${m.fresh ? 'ok' : 'bad'}`}>{m.fresh ? 'работает' : 'отстал'} · {ago(m.lag)}</span>
      </div>
      <div className="st-big"><b>{num(m.saved)}</b><span>запросов</span></div>
      <span className="st-mono dim">столько сберегли сегодня</span>
      <span className="st-mono dim">на потоке {m.cols.length} из {total} коллекций слежек</span>
      <span className="st-mono dim">обновлений без скачивания {num(m.loads)} · скачали целиком {num(m.full)}</span>
      <span className={`st-mono ${m.page_first ? 'warn' : 'dim'}`}>старый способ был быстрее: {num(m.page_first)} раз</span>
    </section>
  )
}

function People({ p }) {
  return (
    <section className="st-card">
      <div className="st-row">
        <span className="st-label">СЕЙЧАС В OVERWATCH</span>
        <span className="st-mono dim">{p.web ? `из браузера ${p.web}` : 'за 75 с'}</span>
      </div>
      <div className="st-big"><b>{p.now}</b><span>{people(p.now)}</span></div>
      {p.tg.map((u, i) => (
        <div className="st-person" key={i}>
          <span>{personName(u)}</span>
          <span className="st-mono dim">{screenRu(u.where)} · {ago(u.ago)}</span>
        </div>
      ))}
    </section>
  )
}

function Overwatches({ o }) {
  const tools = Object.entries(o.by_tool || {}).sort((a, b) => b[1] - a[1])
  return (
    <section className="st-card">
      <div className="st-row">
        <span className="st-label">OVERWATCHES · ИНСТРУМЕНТЫ</span>
        <span className="st-mono dim">у {o.people_running} из {o.people} чел.</span>
      </div>
      <div className="st-big"><b>{o.running}</b><span>работают</span>
        <em className="dim">выкл. {o.off}{o.paused ? ` · пауза ${o.paused}` : ''}{o.blocked ? ` · бот заблокирован ${o.blocked}` : ''}</em>
      </div>
      <div className="st-legend">
        {tools.map(([id, n]) => {
          const t = TOOL[id] || { name: id, color: '#a78bfa' }
          return <span key={id} style={{ color: t.color }}>{t.name.toUpperCase()} {n}</span>
        })}
      </div>
      {o.full > 0 && <div className="st-mono dim">все {o.limit} мест заняты у {o.full} чел.</div>}
    </section>
  )
}
