import { useState } from 'react'

// Маркеты в шторке настройки (21.12.2026): одной строкой «Все 5 маркетов · ИЗМЕНИТЬ ›»,
// по тапу раскрываются кнопками. ui — общие надписи (cfgText.js → ui)
export default function MarketsField({ label, options, value, onChange, color, ui }) {
  const [open, setOpen] = useState(false)
  const toggle = m => onChange(options.filter(x => (x === m ? !value.includes(x) : value.includes(x))))
  if (!open) {
    return (
      <button className="eq-mk-row" onClick={() => setOpen(true)}>
        <span>{label}: <b>{value.length === options.length ? ui.marketsAll(options.length) : value.join(', ') || '—'}</b></span>
        <em style={{ color }}>{ui.change}</em>
      </button>
    )
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ display: 'flex', alignItems: 'center' }}>
        <b style={{ flex: 1, fontSize: 14.5, fontWeight: 800 }}>{label}</b>
        <button className="eq-mk-done" style={{ color }} onClick={() => setOpen(false)}>{ui.done}</button>
      </div>
      <div className="eq-chips">
        {options.map(m => (
          <button key={m} onClick={() => toggle(m)} aria-pressed={value.includes(m)} className="eq-chip"
            style={value.includes(m) ? { background: `${color}29`, borderColor: `${color}99`, color: '#fff' } : undefined}>{m}</button>
        ))}
      </div>
    </div>
  )
}
