import './equipment.css'

// Глаз Overwatch — переключатель инструмента (10.12.2026, вместо зелёного вкл/выкл из макета).
// Открыт — инструмент следит, закрыт — выключен. Веко закрывается сжатием глаза по высоте,
// поверх проступает закрытое веко с ресницами.
export default function Eye({ on, color, label, onToggle }) {
  return (
    <button className={`eq-eye${on ? ' on' : ''}`} onClick={onToggle} aria-pressed={on} aria-label={label}
      style={{ '--c': color }}>
      <svg width="40" height="24" viewBox="0 0 44 26" fill="none" strokeLinecap="round" aria-hidden="true">
        <g className="open">
          <path d="M4 13Q22-1 40 13Q22 27 4 13Z" stroke="var(--c)" strokeWidth="2" />
          <circle cx="22" cy="13" r="6.2" stroke="var(--c)" strokeWidth="1.8" />
          <circle className="pupil" cx="22" cy="13" r="2.6" fill="var(--c)" />
        </g>
        <g className="shut" stroke="currentColor" strokeWidth="2">
          <path d="M4 13Q22 25 40 13" />
          <path d="M12 18.4 10 22M22 20v4M32 18.4l2 3.6" strokeWidth="1.6" />
        </g>
      </svg>
    </button>
  )
}
