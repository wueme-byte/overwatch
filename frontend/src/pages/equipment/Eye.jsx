import './equipment.css'

// Глаз Overwatch (10.12.2026): открыт — следит, закрыт — выключен. Один и тот же везде:
// фирменный фиолетовый, не зависит от цвета инструмента.
//   EyeGlyph — сам рисунок 24×14 (кнопка «Следить» на экране коллекции, плашки слежек)
//   Eye      — кнопка-переключатель 44×36 вокруг него (плашки в Equipment)

export function EyeGlyph({ on }) {
  return (
    <span className={`eq-glyph${on ? ' on' : ''}`} aria-hidden="true">
      <svg width="24" height="14" viewBox="0 0 24 14" fill="none" strokeLinecap="round">
        <g className="open">
          <path d="M1.2 7C4.4 2.4 8 .8 12 .8s7.6 1.6 10.8 6.2C19.6 11.6 16 13.2 12 13.2S4.4 11.6 1.2 7Z"
            stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
          <g className="iris">
            <circle cx="12" cy="7" r="3.6" fill="currentColor" />
            <circle cx="12" cy="7" r="1.5" fill="#0a0703" />
            <circle cx="13.3" cy="5.7" r=".75" fill="#fff" />
          </g>
        </g>
        <g className="shut" stroke="currentColor" strokeWidth="1.5">
          <path d="M1.2 6.2C4.6 9.6 8.2 10.8 12 10.8s7.4-1.2 10.8-4.6" />
          <path d="M5.6 9.4 4.6 11.6M12 10.8v2.4M18.4 9.4l1 2.2" strokeWidth="1.2" />
        </g>
      </svg>
    </span>
  )
}

export default function Eye({ on, label, onToggle }) {
  if (!onToggle) {      // только показывает (Portfolio, 13.12): открыт — следит, закрыт — нет
    return <span className="eq-eye ro" role="img" aria-label={label}><EyeGlyph on={on} /></span>
  }
  return (
    <button className="eq-eye" onClick={onToggle} aria-pressed={on} aria-label={label}>
      <EyeGlyph on={on} />
    </button>
  )
}
