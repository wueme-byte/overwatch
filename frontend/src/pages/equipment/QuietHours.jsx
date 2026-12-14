import { useEffect, useRef, useState } from 'react'
import { canWatch, getPrefs, setQuiet } from '../../api/watches'
import useSheetDrag from '../../hooks/useSheetDrag'
import { FAILED, notify } from '../../lib/notify'

// Тихие часы (14.12.2026, шаг 10): ночью сообщения слежек без звука, утром одна сводка «за ночь».
// Строка в Equipment под Portfolio; тап — шторка: включить, с какого часа и до какого (по времени телефона).

const MONO = "'JetBrains Mono', ui-monospace, monospace"
const HOURS = Array.from({ length: 24 }, (_, h) => h)
const hh = h => `${String(h).padStart(2, '0')}:00`

export default function QuietHours() {
  const [p, setP] = useState(null)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!canWatch()) return
    let alive = true
    getPrefs().then(r => alive && setP(r)).catch(() => {})
    return () => { alive = false }
  }, [])
  if (!p) return null
  return (
    <>
      <button className="eq-qh" onClick={() => setOpen(true)}>
        <span className="eq-qh-ic" aria-hidden="true">🌙</span>
        <span style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 2, textAlign: 'left' }}>
          <b style={{ fontSize: 14, color: '#fff' }}>Quiet hours</b>
          <span style={{ fontSize: 12, color: 'rgba(255,255,255,.5)' }}>
            {p.quiet_on ? `${hh(p.quiet_from)}–${hh(p.quiet_to)} · no sound, morning summary` : 'Pings with sound around the clock'}
          </span>
        </span>
        <span style={{ font: `700 11px ${MONO}`, letterSpacing: '.12em', color: p.quiet_on ? '#a78bfa' : 'rgba(255,255,255,.4)' }}>
          {p.quiet_on ? 'ON' : 'OFF'}
        </span>
      </button>
      {open && <QuietSheet p={p} onClose={() => setOpen(false)} onSaved={r => { setP(r); setOpen(false) }} />}
    </>
  )
}

function QuietSheet({ p, onClose, onSaved }) {
  const [on, setOn] = useState(!!p.quiet_on)
  const [start, setStart] = useState(p.quiet_from)
  const [end, setEnd] = useState(p.quiet_to)
  const [busy, setBusy] = useState(false)
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)

  async function save() {
    setBusy(true)
    try { onSaved(await setQuiet(on, start, end)) } catch { notify(FAILED); setBusy(false) }
  }

  return (
    <div style={{ position: 'fixed', inset: 0, zIndex: 60 }}>
      <button ref={backdropRef} aria-label="Close" onClick={onClose} style={{ position: 'absolute', inset: 0, border: 0, background: 'rgba(0,0,0,.6)' }} />
      <div ref={sheetRef} className="eq-sheet" style={{ '--c': '#a78bfa' }}>
        <i aria-hidden="true" style={{ alignSelf: 'center', width: 40, height: 4, borderRadius: 2, background: 'rgba(255,255,255,.2)' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 22 }}>🌙</span>
          <b style={{ fontSize: 20 }}>Quiet hours</b>
        </div>
        <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.5, color: 'rgba(255,255,255,.7)' }}>
          At night pings arrive without sound. In the morning you get one summary of everything found overnight.
        </p>
        <button className={`eq-switch${on ? ' on' : ''}`} onClick={() => setOn(v => !v)} aria-pressed={on}>
          <span>Quiet hours</span><i><b /></i>
        </button>
        <div className="eq-qh-times" style={{ opacity: on ? 1 : 0.4 }}>
          <label><span>From</span>
            <select value={start} disabled={!on} onChange={e => setStart(Number(e.target.value))}>
              {HOURS.map(h => <option key={h} value={h}>{hh(h)}</option>)}
            </select>
          </label>
          <label><span>To</span>
            <select value={end} disabled={!on} onChange={e => setEnd(Number(e.target.value))}>
              {HOURS.map(h => <option key={h} value={h}>{hh(h)}</option>)}
            </select>
          </label>
        </div>
        <button className="eq-deploy" onClick={save} disabled={busy || (on && start === end)} style={{ background: '#a78bfa' }}>
          {busy ? 'Saving…' : 'Save'}
        </button>
        <span style={{ textAlign: 'center', fontSize: 12, color: 'rgba(255,255,255,.45)' }}>By your phone’s time</span>
      </div>
    </div>
  )
}
