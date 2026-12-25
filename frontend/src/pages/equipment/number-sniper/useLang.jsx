import { useState } from 'react'
import { LANGS, initialLang, saveLang } from '../toolInfo'
import Flags from '../Flags'

/** Язык экрана — тот же, что у карточек инструментов: { lang, dir, flags }. */
export default function useLang() {
  const [lang, setLang] = useState(initialLang)
  return {
    lang, dir: LANGS.find(l => l.id === lang).rtl ? 'rtl' : 'ltr',
    flags: <Flags lang={lang} onPick={id => { setLang(id); saveLang(id) }} />,
  }
}
