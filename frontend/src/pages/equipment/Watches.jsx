import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { askWriteAccess, canWatch, listHits, listWatches, prepareWatchSearch, setWatchActive, unblockWatches } from '../../api/watches'
import WatchRow from './WatchRow'
import { fmt, toolOf } from './watchLine'

// Слежки в Equipment (11.12.2026): плашка = слежка. Глаз — включить / пауза.
//   sniper — сохранённый поиск («Overwatch this search» на экране коллекции); тап — открыть его в Search;
//   остальные инструменты (Under model, Black hunter и др., 12.12) ставятся через «+» → Configure.
// Список приходит от Equipment (index.jsx): по нему же горят квадраты инструментов.
// Ниже — «Recent hits»: последние срабатывания (шаг 10 чек-листа уведомлений).

const MONO = "'JetBrains Mono', ui-monospace, monospace"

function ago(t) {
  const s = Math.max(0, Date.now() / 1000 - t)
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}

function openLink(url) {
  const tg = window.Telegram?.WebApp
  if (tg?.openLink) tg.openLink(url)
  else window.open(url, '_blank', 'noopener')
}

export default function Watches({ items, setItems }) {
  const navigate = useNavigate()
  const [hits, setHits] = useState(null)
  const allowed = canWatch()

  useEffect(() => {
    if (!allowed) return
    let alive = true
    listHits().then(r => alive && setHits(r.items)).catch(() => alive && setHits([]))
    return () => { alive = false }
  }, [allowed])

  if (!allowed || items === null) return null

  async function toggle(w) {
    setItems(prev => prev.map(x => x.id === w.id ? { ...x, active: !w.active } : x))   // сразу, не ждём сервер
    try {
      await setWatchActive(w.id, !w.active)
    } catch {
      setItems(prev => prev.map(x => x.id === w.id ? { ...x, active: w.active } : x))
    }
  }

  // бот не может написать (человек остановил бота) — слежки стоят; включить одним тапом (12.12)
  async function turnOn() {
    await askWriteAccess()
    try {
      await unblockWatches()
      setItems((await listWatches()).items)
    } catch { /* не вышло — строка останется */ }
  }

  function open(w) {
    prepareWatchSearch(w.tool === 'sniper' || !w.tool ? w : { ...w, models: [], backdrops: w.tool === 'black' ? w.backdrops : [] })
    navigate('/search')
  }

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
        <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.4)' }}>YOUR OVERWATCHES</span>
        <span style={{ font: `700 11px ${MONO}`, color: '#7c8593' }}>{items.length} / 10</span>
      </div>
      {items.some(w => w.blocked) && (
        <div role="alert" style={{
          borderRadius: 12, padding: '10px 12px', display: 'flex', alignItems: 'center', gap: 10,
          border: '1px solid rgba(251,191,36,.45)', background: 'rgba(251,191,36,.08)',
        }}>
          <span style={{ flex: 1, fontSize: 12.5, lineHeight: 1.4, color: '#fde68a' }}>
            Messages are off — the bot can’t reach you, so your overwatches are paused.
          </span>
          <button onClick={turnOn} style={{
            flex: 'none', height: 34, padding: '0 12px', borderRadius: 10, border: 0, cursor: 'pointer',
            background: '#fbbf24', color: '#1a1206', font: '800 12.5px Manrope, sans-serif',
          }}>Turn on</button>
        </div>
      )}
      {items.length === 0 ? (
        <div style={{
          borderRadius: 12, border: '1px dashed rgba(167,139,250,.35)', padding: '12px 14px',
          fontSize: 12.5, lineHeight: 1.45, color: 'rgba(255,255,255,.55)',
        }}>
          Open a collection in Search, pick models and backdrops, then tap <b style={{ color: '#c4b5fd' }}>Overwatch this search</b>.
          The bot pings you in Telegram when a lot you want appears.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {items.map(w => <WatchRow key={w.id} w={w} onOpen={() => open(w)} onToggle={() => toggle(w)} />)}
        </div>
      )}

      {hits?.length > 0 && (
        <>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.4)', marginTop: 4 }}>RECENT HITS</span>
          <div style={{ flexShrink: 0, borderRadius: 12, border: '1px solid rgba(255,255,255,.08)', overflow: 'hidden' }}>
            {hits.slice(0, 8).map((h, i) => {
              const c = toolOf(h).color
              return (
                <button key={`${h.t}-${i}`} onClick={() => h.url && openLink(h.url)} style={{
                  width: '100%', padding: '9px 12px', display: 'flex', alignItems: 'center', gap: 10, cursor: 'pointer',
                  background: 'none', border: 0, borderTop: i ? '1px solid rgba(255,255,255,.06)' : 0,
                  textAlign: 'left', fontFamily: 'inherit', color: '#fff',
                }}>
                  <i aria-hidden="true" style={{ width: 6, height: 6, flex: 'none', borderRadius: '50%', background: c }} />
                  <span style={{ flex: 1, minWidth: 0, fontSize: 12.5, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{h.name}</span>
                  <b style={{ font: `700 12px ${MONO}` }}>{fmt(h.price)}</b>
                  <span style={{ width: 62, textAlign: 'right', fontSize: 11, color: 'rgba(255,255,255,.45)' }}>{ago(h.t)}</span>
                </button>
              )
            })}
          </div>
        </>
      )}
    </>
  )
}
