import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { watchLine } from './watchLine'
import Emblem from './Emblem'
import Flags from './Flags'
import { LANGS, TOOL_INFO, initialLang, saveLang } from './toolInfo'
import { UI, cardText } from './toolText'
import ToolScene from './ToolScene'
import useBackButton from '../../hooks/useBackButton'
import { INNER } from '../../lib/backStack'

// «+ Добавить инструмент» (11.12.2026, смесь макетов A и B):
//   * весь экран темнеет, светятся только инструменты (как в A);
//   * тап — остальные тухнут, выбранный разгорается; над сеткой карточка: что делает,
//     картинка-сценка и пример (21.12 — вместо трёх шагов и строки «> load mdl»);
//   * Configure — шторка настроек (ToolConfig). Sniper настраивается в Search
//     («Overwatch this search»), поэтому у него кнопка ведёт туда.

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

// 21.12.2026 (макет «Инструменты: проще»): название + подзаголовок, картинка-сценка, одна фраза,
// пример как сообщение бота. Три шага и строка «> load mdl» убраны — они повторяли описание
function InfoCard({ t, isOn, lang, setLang, onConfigure, onTurnOff, mine = [] }) {
  const navigate = useNavigate()
  const info = TOOL_INFO[t.id]
  const text = cardText(t.id, lang)
  const ui = UI[lang] || UI.en
  const dir = LANGS.find(l => l.id === lang)?.rtl ? 'rtl' : 'ltr'
  const c = t.color
  return (
    <div key={t.id} className="eq-info" style={{ '--c': c }}>
      <Flags lang={lang} onPick={setLang} />
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <span className="eq-info-ic">
          <Emblem t={t} size={34} live />
        </span>
        <span dir={dir} style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 2 }}>
          <b style={{ font: "700 18px 'Chakra Petch', sans-serif", letterSpacing: '.08em', textTransform: 'uppercase' }}>{t.name}</b>
          <span style={{ font: "700 12.5px 'Manrope Variable', Manrope, sans-serif", color: c }}>{text.tag}</span>
        </span>
        <span className="eq-info-free">{isOn ? `${ui.on} · ` : ''}{ui.free}</span>
      </div>
      <ToolScene id={t.id} caption={text.caption} rtl={dir === 'rtl'} />
      <p dir={dir} style={{ margin: 0, fontSize: 14.5, lineHeight: 1.45, fontWeight: 600, color: '#fff' }}>{text.about}</p>
      <div className="eq-bot">
        <span dir={dir}>{ui.bot}</span>
        <p>{info.example[0]}<br /><b style={{ color: c }}>{info.example[1]}</b></p>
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
        <>
          <span dir={dir} style={{ textAlign: 'center', fontSize: 12, color: 'rgba(255,255,255,.55)' }}>{text.where}</span>
          <button className="eq-info-go" onClick={() => navigate('/search', { state: { tool: t.id } })}>{ui.search}</button>
        </>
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

// ничего не выбрано — все обычные; выбран один — он ярче, остальные гаснут
function tileState(id, selected) {
  if (!selected) return ''
  return id === selected ? 'hot' : 'dim'
}

export default function ToolPicker({ tools, on, selected, onSelect, onClose, onConfigure, onTurnOff, watches = [] }) {
  const t = tools.find(x => x.id === selected)
  const [lang, setLangState] = useState(initialLang)
  const setLang = id => { setLangState(id); saveLang(id) }
  // 25.12: крестик и «Назад» с карточки инструмента — обратно к выбору, а не сразу на экран Equipment
  const back = () => (t ? onSelect(null) : onClose())
  useBackButton(back, INNER)
  return (
    <div className="eq-picker" role="dialog" aria-label="Pick a tool">
      <button className="eq-picker-bg" aria-label="Close" onClick={back} />
      <div className={`eq-picker-body${t ? '' : ' pick'}`}>
        {/* 25.12: крестик — в одной строке с заголовком, прямо над плитками или карточкой (висел один вверху экрана) */}
        <div className="eq-picker-head" style={{ '--c': t?.color || '#ffb547' }}>
          <span className="eq-picker-hint">{!t && 'PICK A TOOL'}</span>
          <button className="eq-picker-x" aria-label={t ? 'Back to tools' : 'Close'} onClick={back}>
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 2.5l9 9M11.5 2.5l-9 9" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
          </button>
        </div>
        {t && <InfoCard t={t} isOn={on.has(t.id)} lang={lang} setLang={setLang} onConfigure={onConfigure} onTurnOff={onTurnOff}
            mine={watches.filter(w => (w.tool || 'sniper') === t.id)} />}
        <div className="eq-tiles">
          {tools.map((x, i) => (
            <ToolTile key={x.id} t={x} i={i}
              state={tileState(x.id, selected)}
              onClick={() => onSelect(x.id === selected ? null : x.id)} />
          ))}
        </div>
        {!t && <span style={{ textAlign: 'center', fontSize: 12.5, color: 'rgba(255,255,255,.5)' }}>Tap a tool to see what it does</span>}
      </div>
    </div>
  )
}
