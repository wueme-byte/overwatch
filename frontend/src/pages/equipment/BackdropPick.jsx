import { useMemo, useState } from 'react'
import { backdropCss } from '../../lib/backdropColors'

// Выбор фонов: в коллекции их до ~80 — свёрнуты: выбранные + «Choose ›», раскрываются со строкой поиска
// text — надписи на языке настройки (Under model); без него — английский (Bot Buy)
const EN = { allBackdrops: 'Any backdrop', choose: 'Choose ›', findBackdrop: 'Search backdrop', ready: 'Done' }

export default function BackdropPick({ all: allBackdrops, value: backdrops, onChange, loading = false, text = EN }) {
  const [bdOpen, setBdOpen] = useState(false)
  const [bdQ, setBdQ] = useState('')
  const [picked, setPicked] = useState([])
  const shownBackdrops = useMemo(() => {
    const q = bdQ.trim().toLowerCase()
    const fit = q ? allBackdrops.filter(b => b.toLowerCase().includes(q)) : allBackdrops
    return [...fit.filter(b => picked.includes(b)), ...fit.filter(b => !picked.includes(b))]
  }, [allBackdrops, bdQ, picked])
  const toggle = b => onChange(backdrops.includes(b) ? backdrops.filter(y => y !== b) : [...backdrops, b])
  // выбранные раньше — сверху; порядок застывает при открытии, чтобы кнопки не прыгали под пальцем
  const show = () => { setPicked(backdrops); setBdOpen(true) }

  return (
    <>
      <div className="stk-chips">
        {!bdOpen && (
          <>
            {!backdrops.length && <span className="stk-chip on">{text.allBackdrops}</span>}
            {backdrops.map(b => (
              <button key={b} className="stk-chip on" onClick={() => toggle(b)}>
                <i style={{ background: backdropCss(b) }} />{b} ×
              </button>
            ))}
            <button className="stk-chip" disabled={loading} onClick={show}>{loading ? '…' : text.choose}</button>
          </>
        )}
      </div>
      {bdOpen && (
        <div className="stk-bd">
          <input className="stk-search" placeholder={text.findBackdrop} value={bdQ} onChange={e => setBdQ(e.target.value)} />
          <div className="stk-chips stk-bd-list">
            <button className={`stk-chip${!backdrops.length ? ' on' : ''}`} onClick={() => onChange([])}>{text.allBackdrops}</button>
            {shownBackdrops.map(b => (
              <button key={b} className={`stk-chip${backdrops.includes(b) ? ' on' : ''}`}
                onClick={() => toggle(b)}>
                <i style={{ background: backdropCss(b) }} />{b}
              </button>
            ))}
          </div>
          <button className="stk-chip on" style={{ alignSelf: 'flex-end' }} onClick={() => { setBdOpen(false); setBdQ('') }}>{text.ready}</button>
        </div>
      )}
    </>
  )
}
