import { TOOLS } from '../../equipment/tools'
import Dec from './Dec'

/* Слежек нет — приглашение в Equipment (14.12.2026) вместо строки «No overwatches yet».
   Радар: луч обходит круг, и каждый инструмент вспыхивает своим цветом, когда луч проходит по нему
   (задержка вспышки = угол / 360 × период луча). Ниже — что это даёт и кнопка в Equipment. */

const SWEEP_S = 4.2
const R = 36            // % от центра радара до значков

export default function OverwatchInvite({ onOpen }) {
  return (
    <button className="hqi" onClick={onOpen}>
      <span className="hqi-radar" aria-hidden="true">
        <svg viewBox="0 0 100 100">
          <circle cx="50" cy="50" r="48" /><circle cx="50" cy="50" r="33" /><circle cx="50" cy="50" r="18" />
          <path d="M50 2v96M2 50h96" />
        </svg>
        <i className="hqi-sweep" style={{ animationDuration: `${SWEEP_S}s` }} />
        {TOOLS.map((t, i) => {
          const a = (i / TOOLS.length) * 360 + 20
          const rad = a * Math.PI / 180
          return (
            <span key={t.id} className="hqi-blip" style={{
              left: `${50 + R * Math.sin(rad)}%`, top: `${50 - R * Math.cos(rad)}%`, '--c': t.color,
              animationDuration: `${SWEEP_S}s`, animationDelay: `${(a / 360) * SWEEP_S}s`,
            }}>
              <svg viewBox="0 0 24 24"><path d={t.icon} /></svg>
            </span>
          )
        })}
        <i className="hqi-core" />
      </span>
      <span className="hqi-txt">
        <b><Dec text="NO OVERWATCH DEPLOYED" delay={1500} /></b>
        <span>{TOOLS.length} tools watch every market 24/7 and ping you in Telegram the moment a deal shows up.</span>
        <span className="hqi-tags">
          {TOOLS.map(t => <em key={t.id} style={{ '--c': t.color }}>{t.short}</em>)}
        </span>
      </span>
      <span className="hqi-cta">DEPLOY IN EQUIPMENT <span aria-hidden="true">›</span></span>
    </button>
  )
}
