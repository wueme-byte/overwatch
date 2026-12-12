// Живые эмблемы инструментов (12.12.2026, макет «C · Живые эмблемы», выбран пользователем).
// Каждая — маленькая сценка того, что делает инструмент: прицел крутится, цена ныряет под флор,
// стрелки ходят между маркетами, грань камня бликует, график падает, «77» мигает.
// Двигаются только части с классом .em-m, и только когда эмблема «живая»: включённый
// инструмент (.eq-tile.on), выбранный в выборе (.eq-tile.hot) или карточка инструмента
// (.em-live). Анимации — в equipment.css; при «уменьшить движение» стоят.

const SCENES = {
  sniper: c => (
    <>
      <circle cx="22" cy="22" r="13" fill="none" stroke={c} strokeWidth="2" />
      <circle className="em-m em-spin" cx="22" cy="22" r="18" fill="none" stroke={c} strokeWidth="1.4" strokeDasharray="4 5" opacity=".7" />
      <path d="M22 4v8M22 32v8M4 22h8M32 22h8" stroke={c} strokeWidth="2" strokeLinecap="round" />
      <circle className="em-m em-blink" cx="22" cy="22" r="2.6" fill={c} />
    </>
  ),
  model: c => (
    <>
      <path d="M5 30h34" stroke={c} strokeWidth="1.2" strokeDasharray="2 3" opacity=".6" />
      <rect x="8" y="14" width="6" height="16" rx="1.5" fill={c} opacity=".45" />
      <rect x="19" y="11" width="6" height="19" rx="1.5" fill={c} opacity=".45" />
      <rect className="em-m em-drop" x="30" y="18" width="6" height="12" rx="1.5" fill={c} />
    </>
  ),
  arb: c => (
    <>
      <path className="em-m em-right" d="M7 15h26l-5-5" fill="none" stroke={c} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      <path className="em-m em-left" d="M37 29H11l5 5" fill="none" stroke={c} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </>
  ),
  rares: c => (
    <>
      <path d="M22 6l14 10-14 22L8 16z" fill={c} fillOpacity=".18" stroke={c} strokeWidth="2" strokeLinejoin="round" />
      <path d="M8 16h28M17 16l5 22 5-22" fill="none" stroke={c} strokeWidth="1.2" opacity=".7" />
      <path className="em-m em-shine" d="M14 9l4 5" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" />
    </>
  ),
  black: c => (
    <>
      <circle cx="22" cy="22" r="15" fill="none" stroke={c} strokeWidth="2" />
      <path d="M22 7a15 15 0 000 30z" fill={c} />
      <circle className="em-m em-blink" cx="29" cy="17" r="2" fill={c} />
    </>
  ),
  dip: c => (
    <>
      <path d="M5 34h34" stroke={c} strokeWidth="1.2" opacity=".4" />
      <path className="em-m em-draw" d="M5 12l9 6 7-4 9 14 7 2" fill="none" stroke={c} strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" strokeDasharray="44" />
    </>
  ),
  numbers: c => (
    <text x="22" y="28" textAnchor="middle" fontFamily="'JetBrains Mono', ui-monospace, monospace" fontWeight="700" fontSize="15" fill={c}>
      #7<tspan className="em-m em-blink">77</tspan>
    </text>
  ),
}

export default function Emblem({ t, size = 36, live = false }) {
  const scene = SCENES[t.id]
  if (!scene) {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={t.color} strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={t.icon} /></svg>
    )
  }
  return (
    <svg className={`em${live ? ' em-live' : ''}`} width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
      {scene(t.color)}
    </svg>
  )
}
