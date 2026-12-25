// Загрузка истории продаж (25.12.2026, выбрал владелец): курсор терминала бежит по линии цены, точки
// будущего графика загораются за ним и гаснут. Сверху строка из загрузки маркетов (collection/ListStates.jsx) —
// поэтому всегда по-английски. Курсор на экране один: пока он бежит по линии, в строке его нет.
const RUN = 2              // с — курсор пробегает линию
const DOTS = [[20, 90], [48, 60], [80, 112], [112, 70], [140, 122], [170, 104], [200, 66], [232, 118], [262, 74], [290, 52]]

export function TermLine({ text, done, cursor = true }) {
  return <p className="sh-term" role="status">&gt; {text}{done ? <b>✓</b> : cursor && <i aria-hidden="true">█</i>}</p>
}

export function SalesLoading() {
  return (
    <div className="sh-wait" aria-busy="true">
      <TermLine text="Searching for sales..." cursor={false} />
      <svg viewBox="0 36 340 132" style={{ '--run': `${RUN}s` }} aria-hidden="true">
        <line x1="8" x2="298" y1="86" y2="86" className="sh-lot" />
        {DOTS.map(([x, y]) => <circle key={x} cx={x} cy={y} r="4" style={{ animationDelay: `${x / 298 * RUN}s` }} />)}
        <rect x="4" y="77" width="9" height="18" rx="1" />
      </svg>
    </div>
  )
}
