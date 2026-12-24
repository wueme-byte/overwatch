import { useMemo, useState } from 'react'
import { backdropCss } from '../../../lib/backdropColors'

// Выбор фонов: в коллекции их до ~80 — свёрнуты: выбранные + «Choose ›», раскрываются со строкой поиска
export default function BackdropPick({ all: allBackdrops, value: backdrops, onChange: setBackdrops }) {
  const [bdOpen, setBdOpen] = useState(false)
  const [bdQ, setBdQ] = useState('')
  const shownBackdrops = useMemo(() => {
    const q = bdQ.trim().toLowerCase()
    return q ? allBackdrops.filter(b => b.toLowerCase().includes(q)) : allBackdrops
  }, [allBackdrops, bdQ])

  return (
    <>
      <div className="stk-chips">
        {!bdOpen && (
          <>
            {!backdrops.length && <span className="stk-chip on">Any backdrop</span>}
            {backdrops.map(b => (
              <button key={b} className="stk-chip on" onClick={() => setBackdrops(x => x.filter(y => y !== b))}>
                <i style={{ background: backdropCss(b) }} />{b} ×
              </button>
            ))}
            <button className="stk-chip" onClick={() => setBdOpen(true)}>Choose ›</button>
          </>
        )}
      </div>
      {bdOpen && (
        <div className="stk-bd">
          <input className="stk-search" placeholder="Search backdrop" value={bdQ} onChange={e => setBdQ(e.target.value)} />
          <div className="stk-chips stk-bd-list">
            <button className={`stk-chip${!backdrops.length ? ' on' : ''}`} onClick={() => setBackdrops([])}>Any</button>
            {shownBackdrops.map(b => (
              <button key={b} className={`stk-chip${backdrops.includes(b) ? ' on' : ''}`}
                onClick={() => setBackdrops(x => x.includes(b) ? x.filter(y => y !== b) : [...x, b])}>
                <i style={{ background: backdropCss(b) }} />{b}
              </button>
            ))}
          </div>
          <button className="stk-chip on" style={{ alignSelf: 'flex-end' }} onClick={() => { setBdOpen(false); setBdQ('') }}>Done</button>
        </div>
      )}
    </>
  )
}
