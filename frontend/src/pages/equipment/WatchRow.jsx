import { useState } from 'react'
import ConfirmDelete from './ConfirmDelete'
import Emblem from './Emblem'
import Eye from './Eye'
import { toolOf, watchLine } from './watchLine'

// Строка слежки (12.12.2026): одна и та же в Equipment (Watches.jsx) и в Portfolio
// (hq/components/Overwatches.jsx) — решение пользователя «плашки как в Equipment».
// Сверху — инструмент, под ним коллекция и условие (12.12, решение пользователя).
// Цвет — инструмента; тап по строке — onOpen (поиск слежки в Search), глаз — onToggle,
// красный крестик — onDelete после подтверждения (ConfirmDelete).

export default function WatchRow({ w, onOpen, onToggle, onDelete }) {
  const tool = toolOf(w)
  const c = tool.color
  const [asking, setAsking] = useState(false)     // открыто ли «удалить?»
  return (
    <div style={{
      borderRadius: 12, padding: '0 4px 0 0', display: 'flex', alignItems: 'center',
      border: `1px solid ${c}${w.active ? '66' : '2e'}`, background: `${c}${w.active ? '12' : '08'}`,
      transition: 'background .25s, border-color .25s',
    }}>
      <button onClick={onOpen} style={{
        flex: 1, minWidth: 0, padding: '7px 0 7px 12px', display: 'flex', alignItems: 'center', gap: 10,
        background: 'none', border: 0, textAlign: 'left', cursor: 'pointer', fontFamily: 'inherit',
      }}>
        {/* значок — та же живая эмблема, что на плитке инструмента; у включённой слежки двигается */}
        <span style={{ flex: 'none', display: 'flex', opacity: w.active ? 1 : 0.55 }}><Emblem t={tool} size={28} live={w.active} /></span>
        <span style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 1 }}>
          <b style={{ fontSize: 13, lineHeight: 1.3, letterSpacing: '.06em', textTransform: 'uppercase', color: w.active ? '#fff' : 'rgba(255,255,255,0.8)' }}>
            {tool.name}
          </b>
          <span style={{
            fontSize: 11.5, lineHeight: 1.3, color: 'rgba(255,255,255,0.5)',
            whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
          }}>{w.collection} · {watchLine(w)}</span>
        </span>
      </button>
      <Eye on={w.active} onToggle={onToggle} label={`${w.active ? 'Pause' : 'Resume'} ${w.collection} watch`} />
      {/* удалить — маленький красный крестик, только после подтверждения (12.12) */}
      <button className="eq-del" onClick={() => setAsking(true)} aria-label={`Delete ${w.collection} ${tool.name} watch`}>
        <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 2l6 6M8 2l-6 6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
      </button>
      {asking && (
        <ConfirmDelete title={`${tool.name} · ${w.collection}`} onCancel={() => setAsking(false)}
          onConfirm={() => { setAsking(false); onDelete() }} />
      )}
    </div>
  )
}
