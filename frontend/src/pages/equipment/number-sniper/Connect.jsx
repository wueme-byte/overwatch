import { useState } from 'react'
import WatchEye from './WatchEye'

// Человек подключает нашего бота в настройках Telegram. Один список из четырёх шагов: сделанный шаг сам получает галочку,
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
  const { connected, can_view: seen } = data
  const now = connected ? 4 : copied ? 2 : 1              // какой шаг сейчас
  const step = n => ({ n, done: n < now && (n === 1 || connected), now: n === now })
  return (
    <>
      <WatchEye size="mid" big={seen ? 'OK' : `${now}/4`} tone={connected ? '' : 'shut'} arc={(now - 1) * 25} />
      <div className="ns-lead">
        <h1>{connected ? 'One step left' : 'Connect your gifts'}</h1>
        <p className="ns-sub ns-mid">{connected ? 'The bot is connected. Now let it see your gifts.' : 'Free, no Premium needed. The bot can only look, it cannot send or sell your gifts.'}</p>
      </div>
      <ol className="ns-steps">
        <Step {...step(1)} title="Copy the bot name">
          <button className="ns-copy" onClick={async () => setCopied(await copyText(BOT) ? 'yes' : 'no')}>
            <span>{BOT}</span><em>{copied === 'yes' ? 'Copied' : 'Copy'}</em>
          </button>
          {copied === 'no' && <small>Could not copy. Type the name by hand.</small>}
        </Step>
        <Step {...step(2)} title="Add it in Telegram">Open Telegram Settings, tap <b>Chat Automation</b> and paste the name.</Step>
        <Step {...step(3)} title="Keep your chats private">Choose <b>Only Selected Chats</b> and pick just the Overwatch bot.</Step>
        <Step {...step(4)} title="Show your gifts">In <b>Manage Gifts and Stars</b> turn on <b>View Gifts and Stars</b>. Leave the rest off.</Step>
      </ol>
      <p className="ns-safe" role="status">{connected ? 'Waiting for step 4…' : 'This page updates by itself'}</p>
      <button className="ns-link ns-best" onClick={onRange}>Try practice first</button>
    </>
  )
}

const Step = ({ n, done, now, title, children }) => (
  <li className={done ? 'done' : now ? 'now' : ''} aria-current={now ? 'step' : undefined}>
    <i>{done ? <svg role="img" aria-label="Done" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg> : n}</i>
    <div><b>{title}</b><div>{children}</div></div>
  </li>
)
