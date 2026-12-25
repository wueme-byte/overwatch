// Загрузка истории продаж (25.12.2026, выбрал владелец): линия цены и точки будущего графика плавно загораются
// и гаснут, сверху строка из терминала загрузки маркетов (collection/ListStates.jsx) — поэтому всегда по-английски.
const DOTS = [[20, 90], [48, 60], [80, 112], [112, 70], [140, 122], [170, 104], [200, 66], [232, 118], [262, 74], [290, 52]]

export function TermLine({ text, done }) {
  return <p className="sh-term" role="status">&gt; {text}{done ? <b>✓</b> : <i aria-hidden="true">█</i>}</p>
}

export function SalesLoading() {
  return (
    <div className="sh-wait" aria-busy="true">
      <TermLine text="Searching for sales..." />
      <svg viewBox="0 0 340 168" aria-hidden="true">
        <line x1="8" x2="298" y1="86" y2="86" className="sh-lot" />
        {DOTS.map(([x, y]) => <circle key={x} cx={x} cy={y} r="4" />)}
      </svg>
    </div>
  )
}
