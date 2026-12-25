import { useState } from 'react'
import { Step } from './parts'
import { OpenSettings, Rights } from './Permit'
import usePermit from './usePermit'
import WatchEye from './WatchEye'

// Человек подключает нашего бота в настройках Telegram. Один список из трёх шагов: сделанный шаг сам получает галочку,
// текущий подсвечен. Premium для этого не нужен (Bot API). Пристрелка доступна и без подключения.
const BOT = '@overwatch_sniper_bot'

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true } catch { /* в части телефонов буфер закрыт — старый способ */ }
  const field = Object.assign(document.createElement('textarea'), { value: text, readOnly: true })
  field.style.cssText = 'position:fixed;top:0;opacity:0'
  document.body.append(field)
  field.select()
  const ok = document.execCommand('copy')
  field.remove()
  return ok
}

export default function Connect({ data, onRange }) {
  const [copied, setCopied] = useState('')              // '' | 'yes' | 'no'
  const { t, dir, say, flags } = usePermit()
  const { connected, can_view: seen } = data
  const now = connected ? 3 : copied ? 2 : 1              // какой шаг сейчас
  const step = n => ({ n, done: n < now, now: n === now })
  return (
    <>
      <WatchEye size="mid" big={seen ? 'OK' : `${now}/3`} tone={connected ? '' : 'shut'} arc={(now - 1) * 33} />
      {flags}
      <div className="ns-permit" dir={dir}>
        <div className="ns-lead">
          <h1>{connected ? t.almost : t.title}</h1>
          <p className="ns-sub ns-mid">{connected ? t.almostSub : t.sub}</p>
        </div>
        <ol className="ns-steps">
          <Step {...step(1)} title={say(t.find)}>
            {say(t.way)}
            {/* копируем в том же нажатии, что открывает настройки: после ухода со страницы буфер уже закрыт */}
            <OpenSettings onClick={() => { copyText(BOT).then(ok => setCopied(ok ? 'yes' : 'no')) }}>{t.copyOpen}</OpenSettings>
            {copied === 'no' && <small>{t.noCopy} <bdi>{BOT}</bdi></small>}
          </Step>
          <Step {...step(2)} title={t.add}><bdi className="ns-bot">{BOT}</bdi>{say(t.addText)}</Step>
          <Step {...step(3)} title={t.one}>{say(t.tickText)}<Rights names={t.names} need={[0]} leave={t.leave} /></Step>
        </ol>
        <p className="ns-safe" role="status">{t.wait}</p>
        <button className="ns-link ns-best" onClick={onRange}>{t.practice}</button>
      </div>
    </>
  )
}
