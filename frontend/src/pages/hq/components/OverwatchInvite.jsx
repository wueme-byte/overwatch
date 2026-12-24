import { TOOLS } from '../../equipment/tools'
import Dec from './Dec'

/* Слежек нет — приглашение в Equipment (14.12.2026, выбран «веер»): карты инструментов
   раздаются веером, потом по очереди приподнимаются; кнопка ведёт в Equipment. */

const Icon = ({ d }) => <svg viewBox="0 0 24 24"><path d={d} /></svg>

export default function OverwatchInvite({ onOpen }) {
  const n = TOOLS.length, mid = (n - 1) / 2
  return (
    <button className="hqw" onClick={onOpen}>
      <span className="hqw-fan" aria-hidden="true">
        {TOOLS.map((t, i) => (
          <span key={t.id} className="hqw-card" style={{ '--c': t.color, '--x': `${(i - mid) * 38}px`, '--r': `${(i - mid) * 7}deg`, '--y': `${(i - mid) ** 2 * 1.5}px`, '--d': `${i * 0.06}s` }}>
            <Icon d={t.icon} /><b>{t.short}</b>
          </span>
        ))}
      </span>
      <span className="hqw-txt">
        <b><Dec text="YOUR TOOLS ARE IDLE" delay={1500} /></b>
        <span>Pick one in Equipment — it watches the markets 24/7 and pings you when a deal shows up.</span>
      </span>
      <span className="hqw-glow"><span className="hqw-cta">OPEN EQUIPMENT <span aria-hidden="true">›</span></span></span>
    </button>
  )
}
