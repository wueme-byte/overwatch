/* Оружейная: четыре инструмента — четыре слота 1–4, над ними характеристики выбранного.
   Полоски: сплошная часть — бесплатно, штриховка — что добавит Pro.
   ПОКА ЗАГЛУШКА: инструментов в приложении ещё нет, поэтому статус у всех «SOON»,
   а цифры на полосках — задуманные лимиты, не работающие настройки. */

import { TOOLS } from './tools'
import Dec from './Dec'

const ICONS = {
  s: <><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="2" /><path d="M12 1v4M12 19v4M1 12h4M19 12h4" /></>,
  r: <><path d="M12 2 2 7l10 5 10-5-10-5z" /><path d="m2 17 10 5 10-5M2 12l10 5 10-5" /></>,
  f: <><path d="M3 7l6 6 4-4 8 8" /><path d="M15 17h6v-6" /></>,
  n: <path d="M9 2 6 22M18 2l-3 20M3 8h19M2 16h19" />,
  l: <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>,
}
const Icon = ({ k, color, size = 24 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[k]}</svg>
)

const Bar = ({ now, pro, color }) => (
  <div className="hql-bar"><i style={{ width: `${now}%`, background: color }} />{pro > now && <u />}</div>
)

export function Weapon({ t }) {
  const col = t.lock ? '#ffb547' : t.c
  return (
    <div className="hql-wp" style={t.lock
      ? { background: 'rgba(255,181,71,.05)', borderColor: 'rgba(255,181,71,.55)' }
      : { borderColor: t.c + '99', background: t.c + '10' }}>
      <div className="hql-wh">
        <Icon k={t.lock ? 'l' : t.i} color={t.c} size={26} />
        <div className="t"><b><Dec text={t.n} delay={1600} /></b><small>{t.d}</small></div>
        <span className="mk" style={{ color: t.c }}>{t.lock ? 'PRO' : 'SOON'}</span>
      </div>
      <div className="hql-bars">
        {t.bars.map(b => [
          <span key={b[0] + 'n'}>{b[0]}</span>,
          <Bar key={b[0] + 'b'} now={b[1]} pro={b[2]} color={col} />,
          <em key={b[0] + 'v'}>{b[3]}</em>,
        ])}
      </div>
      <div className="hql-wn">{t.lock
        ? <><b>Locked.</b> Unlocks with Pro — be first on #1, #777, #1000.</>
        : <>In development. Striped part unlocks with <b>Pro</b>.</>}</div>
    </div>
  )
}

export function Slots({ selected, onSelect }) {
  return (
    <div className="hql-slots">
      {TOOLS.map((t, i) => (
        <button key={t.n} className={`hql-slot${t.lock ? ' lock' : ''}${i === selected ? ' on' : ''}`}
          onClick={() => onSelect(i)} aria-label={t.n} aria-pressed={i === selected}>
          <span className="k">{i + 1}</span>
          <i className="led" style={{ background: t.c, boxShadow: `0 0 8px ${t.c}` }} />
          <Icon k={t.lock ? 'l' : t.i} color={t.lock ? '#ffb547' : t.c} size={26} />
          {/* надпись «расшифровывается» по очереди, после названия инструмента над ними (1600 мс) */}
          <b><Dec text={t.short || t.n} delay={1700 + i * 90} /></b>
        </button>
      ))}
    </div>
  )
}
