// Сколько подарков пустить: делений ровно столько, сколько можно выбрать
export default function Shots({ value, max, onChange }) {
  const set = n => { onChange(n); window.Telegram?.WebApp?.HapticFeedback?.selectionChanged?.() }
  return (
    <div className="ns-shots">
      <b id="ns-shots">Gifts to use</b>
      <div role="radiogroup" aria-labelledby="ns-shots">
        {Array.from({ length: max }, (_, i) => i + 1).map(n => (
          <button key={n} role="radio" aria-checked={n === value} className={n <= value ? 'on' : ''} onClick={() => set(n)}>{n}</button>
        ))}
      </div>
    </div>
  )
}
