import { permitText, pieces } from './permitText'
import useLang from './useLang'

/** Язык и тексты инструкции «подключи бота»; say — выделить названия пунктов Telegram. */
export default function usePermit() {
  const { lang, dir, flags } = useLang()
  const t = permitText(lang)
  return { t, dir, flags, say: text => pieces(text, t.names).map((p, i) => (typeof p === 'string' ? p : <b key={i}><bdi>{p.name}</bdi></b>)) }
}
