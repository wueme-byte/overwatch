import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { watchLine } from './watchLine'
import Emblem from './Emblem'
import { LANGS, TOOL_INFO, UI, initialLang, saveLang, textFor } from './toolInfo'
import { canWatch, setWatchLang } from '../../api/watches'

// «+ Добавить инструмент» (11.12.2026, смесь макетов A и B):
//   * весь экран темнеет, светятся только инструменты (как в A);
//   * тап — остальные тухнут, выбранный разгорается; над сеткой карточка: что делает,
//     как работает, пример; сверху консольная строка «> load mdl» (из B, «Оружейной»);
//   * Configure — шторка настроек (ToolConfig). Sniper настраивается в Search
//     («Overwatch this search»), поэтому у него кнопка ведёт туда.

const MONO = "'JetBrains Mono', ui-monospace, monospace"

export function ToolTile({ t, i, state = '', start = false, onClick }) {
  return (
    <button className={`eq-tile${state ? ` ${state}` : ''}`} style={{ '--c': t.color }}
      onClick={onClick} aria-pressed={state === 'hot'} aria-label={`${t.name}: ${t.what}`}>
      <span className="k">{i + 1}</span>
      {start && <span className="start">START</span>}
      <Emblem t={t} />
      <b>{t.name}</b>
    </button>
  )
}

// флажки языков справа вверху карточки: описание, шаги и кнопки — на выбранном языке
function Flags({ lang, onPick }) {
  return (
    <div className="eq-flags" role="group" aria-label="Language">
      {LANGS.map(l => (
        <button key={l.id} onClick={() => onPick(l.id)} aria-pressed={lang === l.id} aria-label={l.name}
          className={`eq-flag${lang === l.id ? ' on' : ''}`}><span>{l.flag}</span></button>
      ))}
    </div>
  )
}

function InfoCard({ t, isOn, lang, setLang, onConfigure, onTurnOff, mine = [] }) {
  const navigate = useNavigate()
  const info = TOOL_INFO[t.id]
  const text = textFor(t.id, lang)
  const ui = UI[lang] || UI.en
  const rtl = LANGS.find(l => l.id === lang)?.rtl
  const c = t.color
  return (
    <div key={t.id} className="eq-info" style={{ '--c': c }}>
      <div className="eq-info-cmd">
        <span><span style={{ color: '#ffb547' }}>&gt;</span> load {t.short.toLowerCase()}</span>
        <span style={{ color: c }}>[{t.short.toLowerCase()}] ready · 30 s</span>
      </div>
      <Flags lang={lang} onPick={setLang} />
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <span className="eq-info-ic">
          <Emblem t={t} size={34} live />
        </span>
        <span style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <b style={{ font: "700 18px 'Chakra Petch', sans-serif", letterSpacing: '.08em', textTransform: 'uppercase' }}>{t.name}</b>
          <span style={{ font: `700 10px ${MONO}`, letterSpacing: '.1em', color: c }}>{isOn ? 'ON · ' : ''}FREE</span>
        </span>
      </div>
      <p dir={rtl ? 'rtl' : 'ltr'} style={{ margin: 0, fontSize: 14, lineHeight: 1.45, color: '#fff' }}>{text.about}</p>
      <div dir={rtl ? 'rtl' : 'ltr'} style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
        {text.steps.map((s, n) => (
          <span key={n} style={{ display: 'flex', gap: 10, fontSize: 12.5, lineHeight: 1.4, color: 'rgba(255,255,255,.75)' }}>
            <b className="eq-info-n">{n + 1}</b>{s}
          </span>
        ))}
      </div>
      <div style={{ padding: '9px 11px', borderRadius: 12, background: 'rgba(0,0,0,.35)', font: `500 11.5px/1.5 ${MONO}`, color: 'rgba(255,255,255,.7)' }}>
        {ui.eg} <span style={{ color: '#fff' }}>{info.example[0]}</span><br /><b style={{ color: c }}>{info.example[1]}</b>
      </div>
      {/* 14.12: свои слежки этого инструмента — EDIT меняет именно эту (раньше «Change settings» создавал вторую) */}
      {!info.search && mine.length > 0 && (
        <div className="eq-mine">
          <span className="eq-mine-h">YOURS · {mine.length}</span>
          {mine.map(w => (
            <button key={w.id} className="eq-mine-row" onClick={() => onConfigure(t.id, w)}>
              <i className={w.active && !w.blocked ? 'on' : ''} />
              <span><b>{w.collection}</b><small>{watchLine(w)}</small></span>
              <em>EDIT ›</em>
            </button>
          ))}
        </div>
      )}
      {info.search ? (
        <button className="eq-info-go" onClick={() => navigate('/search', { state: { tool: t.id } })}>{ui.search}</button>
      ) : (
        <button className="eq-info-go" onClick={() => onConfigure(t.id)}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><circle cx="16" cy="6" r="2" /><circle cx="10" cy="12" r="2" /><circle cx="18" cy="18" r="2" />
          </svg>
          {mine.length ? ui.another : ui.configure}
        </button>
      )}
      {isOn && !info.search && (
        <button onClick={() => onTurnOff(t.id)} style={{ background: 'none', border: 0, color: 'rgba(255,255,255,.55)', font: '600 13px "Manrope Variable", Manrope, sans-serif', cursor: 'pointer' }}>
          {mine.length > 1 ? `${ui.off} · ${mine.length}` : ui.off}
        </button>
      )}
    </div>
  )
}

export default function ToolPicker({ tools, on, selected, onSelect, onClose, onConfigure, onTurnOff, watches = [] }) {
  const t = tools.find(x => x.id === selected)
  const [lang, setLangState] = useState(initialLang)
  // флаг — и язык сообщений бота: всех уже поставленных слежек и новых (14.12.2026)
  const setLang = id => {
    setLangState(id); saveLang(id)
    if (canWatch()) setWatchLang(id).catch(() => {})
  }
  return (
    <div className="eq-picker" role="dialog" aria-label="Pick a tool">
      <button className="eq-picker-bg" aria-label="Close" onClick={onClose} />
      {/* 13.12: ниже (под кнопками Telegram) и в цвете выбранного инструмента */}
      <button className="eq-picker-x" aria-label="Close" onClick={onClose}
        style={{ '--c': t?.color || '#ffb547' }}>×</button>
      <div className="eq-picker-body">
        {t
          ? <InfoCard t={t} isOn={on.has(t.id)} lang={lang} setLang={setLang} onConfigure={onConfigure} onTurnOff={onTurnOff}
            mine={watches.filter(w => (w.tool || 'sniper') === t.id)} />
          : <span className="eq-picker-hint">PICK A TOOL</span>}
        <div className="eq-tiles">
          {tools.map((x, i) => (
            <ToolTile key={x.id} t={x} i={i}
              state={!selected ? '' : x.id === selected ? 'hot' : 'dim'}
              onClick={() => onSelect(x.id === selected ? null : x.id)} />
          ))}
        </div>
        {!t && <span style={{ textAlign: 'center', fontSize: 12.5, color: 'rgba(255,255,255,.5)' }}>Tap a tool to see what it does</span>}
      </div>
    </div>
  )
}
