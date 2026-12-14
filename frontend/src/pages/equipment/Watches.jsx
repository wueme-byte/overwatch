import { useNavigate } from 'react-router-dom'
import { askWriteAccess, canWatch, deleteWatch, listWatches, prepareWatchSearch, setWatchActive, unblockWatches } from '../../api/watches'
import WatchRow from './WatchRow'
import { FAILED, notify } from '../../lib/notify'

// Слежки в Equipment (11.12.2026): плашка = слежка. Глаз — включить / пауза.
//   sniper — сохранённый поиск («Overwatch this search» на экране коллекции); тап — открыть его в Search;
//   остальные инструменты (Under model, Black hunter и др., 12.12) ставятся через «+» → Configure.
// Список приходит от Equipment (index.jsx): по нему же горят квадраты инструментов.
// «Recent hits» — отдельно, в самом низу Equipment (RecentHits.jsx, 12.12).

const MONO = "'JetBrains Mono', ui-monospace, monospace"

export default function Watches({ items, setItems }) {
  const navigate = useNavigate()
  const allowed = canWatch()

  if (!allowed || items === null) return null

  async function toggle(w) {
    setItems(prev => prev.map(x => x.id === w.id ? { ...x, active: !w.active } : x))   // сразу, не ждём сервер
    try {
      await setWatchActive(w.id, !w.active)
    } catch {
      setItems(prev => prev.map(x => x.id === w.id ? { ...x, active: w.active } : x))
      notify(FAILED)
    }
  }

  // удалить (после подтверждения в строке): сразу убираем из списка, не вышло — возвращаем
  async function remove(w) {
    setItems(prev => prev.filter(x => x.id !== w.id))
    try {
      await deleteWatch(w.id)
    } catch {
      setItems(prev => [...prev, w].sort((a, b) => a.id - b.id))
      notify(FAILED)
    }
  }

  // бот не может написать (человек остановил бота) — слежки стоят; включить одним тапом (12.12)
  async function turnOn() {
    await askWriteAccess()
    try {
      await unblockWatches()
      setItems((await listWatches()).items)
    } catch { notify(FAILED) }       // не вышло — строка останется, человек видит почему
  }

  function open(w) {
    prepareWatchSearch(w.tool === 'sniper' || !w.tool ? w : { ...w, models: [], backdrops: w.tool === 'black' ? w.backdrops : [] })
    navigate('/search')
  }

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
        <span style={{ font: `700 10px ${MONO}`, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.4)' }}>YOUR OVERWATCHES</span>
        <span style={{ font: `700 11px ${MONO}`, color: '#7c8593' }}>{items.length} / 5</span>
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
            background: '#fbbf24', color: '#1a1206', font: '800 12.5px "Manrope Variable", Manrope, sans-serif',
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
          {items.map(w => <WatchRow key={w.id} w={w} onOpen={() => open(w)} onToggle={() => toggle(w)} onDelete={() => remove(w)} />)}
        </div>
      )}

    </>
  )
}
