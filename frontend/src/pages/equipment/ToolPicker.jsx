import { useNavigate } from 'react-router-dom'
import { EyeGlyph } from './Eye'
import { TOOL_INFO } from './toolInfo'

// «+ Добавить инструмент» (11.12.2026, смесь макетов A и B):
//   * весь экран темнеет, светятся только инструменты (как в A);
//   * тап — остальные тухнут, выбранный разгорается; над сеткой карточка: что делает,
//     как работает, пример; сверху консольная строка «> load mdl» (из B, «Оружейной»);
//   * Configure — шторка настроек (ToolConfig). Sniper настраивается в Search
//     («Overwatch this search»), поэтому у него кнопка ведёт туда.

const MONO = "'JetBrains Mono', ui-monospace, monospace"

export function ToolTile({ t, i, state = '', isOn, onClick }) {
  return (
    <button className={`eq-tile${isOn ? ' on' : ''}${state ? ` ${state}` : ''}`} style={{ '--c': t.color }}
      onClick={onClick} aria-pressed={state === 'hot'} aria-label={`${t.name}: ${t.what}`}>
      <span className="k">{i + 1}</span>
      <span className="eye"><EyeGlyph on={isOn} /></span>
      <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke={t.color} strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={t.icon} /></svg>
      <b>{t.name}</b>
    </button>
  )
}

function InfoCard({ t, isOn, onConfigure, onTurnOff }) {
  const navigate = useNavigate()
  const info = TOOL_INFO[t.id]
  const c = t.color
  return (
    <div key={t.id} className="eq-info" style={{ '--c': c }}>
      <div className="eq-info-cmd">
        <span><span style={{ color: '#ffb547' }}>&gt;</span> load {t.short.toLowerCase()}</span>
        <span style={{ color: c }}>[{t.short.toLowerCase()}] ready · 30 s · 5 markets</span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <span className="eq-info-ic">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke={c} strokeWidth="2"
            strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={t.icon} /></svg>
        </span>
        <span style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <b style={{ font: "700 18px 'Chakra Petch', sans-serif", letterSpacing: '.08em', textTransform: 'uppercase' }}>{t.name}</b>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '.1em', color: c }}>{isOn ? 'ON · ' : ''}FREE</span>
        </span>
      </div>
      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.45, color: '#fff' }}>{info.about}</p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
        {info.steps.map((s, n) => (
          <span key={n} style={{ display: 'flex', gap: 10, fontSize: 12.5, lineHeight: 1.4, color: 'rgba(255,255,255,.75)' }}>
            <b className="eq-info-n">{n + 1}</b>{s}
          </span>
        ))}
      </div>
      <div style={{ padding: '9px 11px', borderRadius: 12, background: 'rgba(0,0,0,.35)', font: `500 11.5px/1.5 ${MONO}`, color: 'rgba(255,255,255,.7)' }}>
        e.g. <span style={{ color: '#fff' }}>{info.example[0]}</span><br /><b style={{ color: c }}>{info.example[1]}</b>
      </div>
      {info.search ? (
        <button className="eq-info-go" onClick={() => navigate('/search')}>Set up in Search ›</button>
      ) : (
        <button className="eq-info-go" onClick={() => onConfigure(t.id)}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" />
          </svg>
          {isOn ? 'Change settings' : 'Configure'}
        </button>
      )}
      {isOn && !info.search && (
        <button onClick={() => onTurnOff(t.id)} style={{ background: 'none', border: 0, color: 'rgba(255,255,255,.55)', font: '600 13px Manrope, sans-serif', cursor: 'pointer' }}>
          Turn off
        </button>
      )}
    </div>
  )
}

export default function ToolPicker({ tools, on, selected, onSelect, onClose, onConfigure, onTurnOff }) {
  const t = tools.find(x => x.id === selected)
  return (
    <div className="eq-picker" role="dialog" aria-label="Pick a tool">
      <button className="eq-picker-bg" aria-label="Close" onClick={onClose} />
      <button className="eq-picker-x" aria-label="Close" onClick={onClose}>×</button>
      <div className="eq-picker-body">
        {t
          ? <InfoCard t={t} isOn={on.has(t.id)} onConfigure={onConfigure} onTurnOff={onTurnOff} />
          : <span className="eq-picker-hint">PICK A TOOL</span>}
        <div className="eq-tiles">
          {tools.map((x, i) => (
            <ToolTile key={x.id} t={x} i={i} isOn={on.has(x.id)}
              state={!selected ? '' : x.id === selected ? 'hot' : 'dim'}
              onClick={() => onSelect(x.id === selected ? null : x.id)} />
          ))}
        </div>
        {!t && <span style={{ textAlign: 'center', fontSize: 12.5, color: 'rgba(255,255,255,.5)' }}>Tap a tool to see what it does</span>}
      </div>
    </div>
  )
}
