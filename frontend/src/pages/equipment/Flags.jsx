import { LANGS } from './toolInfo'
import { CFG_LANGS } from './cfgText'

// Флажки языков (11.12.2026): в карточке инструмента — все, в шторках настройки (short) — EN/RU/UK
const SHORT = LANGS.filter(l => CFG_LANGS.includes(l.id))

export default function Flags({ short, lang, onPick }) {
  return (
    <div className="eq-flags" role="group" aria-label="Language">
      {(short ? SHORT : LANGS).map(l => (
        <button key={l.id} onClick={() => onPick(l.id)} aria-pressed={lang === l.id} aria-label={l.name}
          className={`eq-flag${lang === l.id ? ' on' : ''}`}><span>{l.flag}</span></button>
      ))}
    </div>
  )
}
