// Настройка: обычный ползунок (палец, стрелки, чтение вслух) в виде шкалы радара
export default function Wheel({ title, note, value, min, max, onChange, show }) {
  return (
    <label className="ns-wheel" style={{ '--v': (value - min) / Math.max(1, max - min) }}>
      <span><b>{title}</b><em>{show ?? value}</em></span>
      <input type="range" min={min} max={max} step="1" value={value} aria-label={title} aria-valuetext={String(show ?? value)}
        onChange={e => { onChange(+e.target.value); window.Telegram?.WebApp?.HapticFeedback?.selectionChanged?.() }} />
      {note && <small>{note}</small>}
    </label>
  )
}
