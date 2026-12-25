import { useState } from 'react'
import { LANGS, initialLang, saveLang } from '../toolInfo'
import Flags from '../Flags'
import { permitText, pieces } from './permitText'

/** Язык инструкции (тот же, что у карточек инструментов) и её тексты. */
export default function usePermit() {
  const [lang, setLang] = useState(initialLang)
  const t = permitText(lang)
  return {
    t, dir: LANGS.find(l => l.id === lang).rtl ? 'rtl' : 'ltr',
    say: text => pieces(text, t.names).map((p, i) => (typeof p === 'string' ? p : <b key={i}><bdi>{p.name}</bdi></b>)),
    flags: <Flags lang={lang} onPick={id => { setLang(id); saveLang(id) }} />,
  }
}
