/* Оружейная: четыре инструмента — четыре слота 1–4, над ними характеристики выбранного.
   11.12: все четыре инструмента работают (Sniper, Rares, Model floor, Numbers — наблюдатель на
   сервере), статус «LIVE»; настраиваются в Equipment. Цифры на полосках — как работают. Всё бесплатно. */

import { TOOLS } from './tools'
import Dec from './Dec'

const ICONS = {
  s: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="2" /><path d="M12 1v4M12 19v4M1 12h4M19 12h4" /></>,
  r: <><path d="M12 2 2 7l10 5 10-5-10-5z" /><path d="m2 17 10 5 10-5M2 12l10 5 10-5" /></>,
  f: <><path d="M3 7l6 6 4-4 8 8" /><path d="M15 17h6v-6" /></>,
  n: <path d="M9 2 6 22M18 2l-3 20M3 8h19M2 16h19" />,
}
const Icon = ({ k, color, size = 24 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[k]}</svg>
)

const Bar = ({ now, color }) => (
  <div className="hql-bar"><i style={{ width: `${now}%`, background: color }} /></div>
)

export function Weapon({ t }) {
  return (
    <div className="hql-wp" style={{ borderColor: t.c + '99', background: t.c + '10' }}>
      <div className="hql-wh">
        <Icon k={t.i} color={t.c} size={26} />
        <div className="t"><b><Dec text={t.n} delay={1600} /></b><small>{t.d}</small></div>
        <span className="mk" style={{ color: t.c }}>LIVE</span>
      </div>
      <div className="hql-bars">
        {t.bars.map(b => [
          <span key={b[0] + 'n'}>{b[0]}</span>,
          <Bar key={b[0] + 'b'} now={b[1]} color={t.c} />,
          <em key={b[0] + 'v'}>{b[2]}</em>,
        ])}
      </div>
      <div className="hql-wn">Live · free · set it up in Equipment.</div>
    </div>
  )
}

export function Slots({ selected, onSelect }) {
  return (
    <div className="hql-slots">
      {TOOLS.map((t, i) => (
        <button key={t.n} className={`hql-slot${i === selected ? ' on' : ''}`}
          onClick={() => onSelect(i)} aria-label={t.n} aria-pressed={i === selected}>
          <span className="k">{i + 1}</span>
          <i className="led" style={{ background: t.c, boxShadow: `0 0 8px ${t.c}` }} />
          <Icon k={t.i} color={t.c} size={26} />
          {/* надпись «расшифровывается» по очереди, после названия инструмента над ними (1600 мс) */}
          <b><Dec text={t.short || t.n} delay={1700 + i * 90} /></b>
        </button>
      ))}
    </div>
  )
}
