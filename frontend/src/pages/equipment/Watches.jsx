import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { askWriteAccess, canWatch, listWatches, prepareWatchSearch, setWatchActive, unblockWatches } from '../../api/watches'
import Eye from './Eye'

// Слежки «Следить» в Equipment (11.12.2026): плашка = сохранённый поиск. Глаз — включить /
// пауза; тап по плашке — открыть этот поиск в Search с его моделями и фонами.
// Ставятся кнопкой «Overwatch this search» на экране коллекции (search/.../WatchBar.jsx).

const MONO = "'JetBrains Mono', ui-monospace, monospace"
const SNIPER = '#34e07a'
const SNIPER_ICON = 'M12 4a8 8 0 100 16 8 8 0 000-16zM12 2v4M12 18v4M2 12h4M18 12h4'

const fmt = n => String(Math.round(n * 100) / 100)
const listText = (arr, any) => !arr.length ? any
  : arr.length <= 2 ? arr.join(', ') : `${arr.length} ${any.split(' ')[1]}s`

function line(w) {
  const cond = w.mode === 'price' ? `≤ ${fmt(w.price)} TON`
    : w.mode === 'cheaper' && w.price ? `under ${fmt(w.price)} TON` : 'any new lot'
  return `${listText(w.models, 'any model')} · ${listText(w.backdrops, 'any backdrop')} · ${cond}`
}

export default function Watches() {
  const navigate = useNavigate()
  const [items, setItems] = useState(null)
  const allowed = canWatch()

  useEffect(() => {
    if (!allowed) return
    let alive = true
    listWatches().then(r => alive && setItems(r.items)).catch(() => alive && setItems([]))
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
    prepareWatchSearch(w)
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
          {items.map(w => (
            <div key={w.id} style={{
              borderRadius: 12, padding: '0 8px 0 0', display: 'flex', alignItems: 'center',
              border: `1px solid ${SNIPER}${w.active ? '66' : '2e'}`, background: `${SNIPER}${w.active ? '12' : '08'}`,
              transition: 'background .25s, border-color .25s',
            }}>
              <button onClick={() => open(w)} style={{
                flex: 1, minWidth: 0, padding: '7px 0 7px 12px', display: 'flex', alignItems: 'center', gap: 10,
                background: 'none', border: 0, textAlign: 'left', cursor: 'pointer', fontFamily: 'inherit',
              }}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={SNIPER} strokeWidth="2"
                  strokeLinecap="round" aria-hidden="true" style={{ flex: 'none' }}><path d={SNIPER_ICON} /></svg>
                <span style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 1 }}>
                  <b style={{ fontSize: 13, lineHeight: 1.3, color: w.active ? '#fff' : 'rgba(255,255,255,0.8)' }}>{w.collection}</b>
                  <span style={{
                    fontSize: 11.5, lineHeight: 1.3, color: 'rgba(255,255,255,0.5)',
                    whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                  }}>{line(w)}</span>
                </span>
              </button>
              <Eye on={w.active} onToggle={() => toggle(w)} label={`${w.active ? 'Pause' : 'Resume'} ${w.collection} watch`} />
            </div>
          ))}
        </div>
      )}
    </>
  )
}
