import './equipment.css'

// Глаз Overwatch — переключатель инструмента (10.12.2026, вместо зелёного вкл/выкл из макета).
// Открыт — инструмент следит, закрыт — выключен. Один и тот же везде: фирменный фиолетовый,
// не зависит от цвета инструмента. Нажимается вся область 44×36, сам глаз — 24×14.
export default function Eye({ on, label, onToggle }) {
  return (
    <button className={`eq-eye${on ? ' on' : ''}`} onClick={onToggle} aria-pressed={on} aria-label={label}>
      <svg width="24" height="14" viewBox="0 0 24 14" fill="none" strokeLinecap="round" aria-hidden="true">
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
    </button>
  )
}
