import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { askWriteAccess, canWatch, listHits, listWatches, prepareWatchSearch, setWatchActive, unblockWatches } from '../../api/watches'
import Eye from './Eye'
import { TOOLS } from './tools'

// Слежки в Equipment (11.12.2026): плашка = слежка. Глаз — включить / пауза.
//   sniper — сохранённый поиск («Overwatch this search» на экране коллекции); тап — открыть его в Search;
//   model / black — Model floor и Black hunter (12.12), ставятся через «+» → Configure.
// Список приходит от Equipment (index.jsx): по нему же горят квадраты инструментов.
// Ниже — «Recent hits»: последние срабатывания (шаг 10 чек-листа уведомлений).

const MONO = "'JetBrains Mono', ui-monospace, monospace"
const toolOf = w => TOOLS.find(t => t.id === (w.tool || 'sniper')) || TOOLS[0]

const fmt = n => String(Math.round(n * 100) / 100)
const listText = (arr, any) => !arr.length ? any
  : arr.length <= 2 ? arr.join(', ') : `${arr.length} ${any.split(' ')[1]}s`

function line(w) {
  if (w.tool === 'model') {
    return `any model · ${w.params?.under ?? 8}% under its model floor${w.params?.min_lots ? ' · 3+ on sale' : ''}`
  }
  if (w.tool === 'black') return `${w.backdrops.join(', ')} · ≤ floor +${w.params?.over ?? 20}%`
  if (w.tool === 'rares') {
    return `${w.params?.crafted ? 'crafted models' : `rarity ≤ ${w.params?.rarity_max ?? 1}%`} · ≤ floor +${w.params?.over ?? 30}%`
  }
  if (w.tool === 'numbers') return `${(w.params?.patterns || []).join(', ')} · ≤ ${fmt(w.params?.max_price ?? 0)} TON`
  if (w.tool === 'dip') {
    const win = { 900: '15 min', 3600: '1 hour', 86400: '24 hours' }[w.params?.window] || '1 hour'
    return `floor drops ${w.params?.drop ?? 10}% within ${win}`
  }
  if (w.tool === 'arb') {
    return `buy on ${listText(w.markets, 'any market')} · +${w.params?.gap ?? 8}% after fees${w.params?.min_price ? ` · from ${w.params.min_price} TON` : ''}`
  }
  const cond = w.mode === 'price' ? `≤ ${fmt(w.price)} TON`
    : w.mode === 'cheaper' && w.price ? `under ${fmt(w.price)} TON` : 'any new lot'
  return `${listText(w.models, 'any model')} · ${listText(w.backdrops, 'any backdrop')} · ${cond}`
}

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
          {items.map(w => {
            const tool = toolOf(w)
            const c = tool.color
            return (
              <div key={w.id} style={{
                borderRadius: 12, padding: '0 8px 0 0', display: 'flex', alignItems: 'center',
                border: `1px solid ${c}${w.active ? '66' : '2e'}`, background: `${c}${w.active ? '12' : '08'}`,
                transition: 'background .25s, border-color .25s',
              }}>
                <button onClick={() => open(w)} style={{
                  flex: 1, minWidth: 0, padding: '7px 0 7px 12px', display: 'flex', alignItems: 'center', gap: 10,
                  background: 'none', border: 0, textAlign: 'left', cursor: 'pointer', fontFamily: 'inherit',
                }}>
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={c} strokeWidth="2"
                    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: 'none' }}><path d={tool.icon} /></svg>
                  <span style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 1 }}>
                    <b style={{ fontSize: 13, lineHeight: 1.3, color: w.active ? '#fff' : 'rgba(255,255,255,0.8)' }}>
                      {w.collection}{w.tool && w.tool !== 'sniper' ? ` · ${tool.name}` : ''}
                    </b>
                    <span style={{
                      fontSize: 11.5, lineHeight: 1.3, color: 'rgba(255,255,255,0.5)',
                      whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                    }}>{line(w)}</span>
                  </span>
                </button>
                <Eye on={w.active} onToggle={() => toggle(w)} label={`${w.active ? 'Pause' : 'Resume'} ${w.collection} watch`} />
              </div>
            )
          })}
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
