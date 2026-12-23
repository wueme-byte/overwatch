import { useState } from 'react'
import ComboLock from './ComboLock'

// Человек подключает нашего бота в настройках Telegram; экран сам видит, что уже сделано
const BOT = '@overwatch_sniper_bot'

export default function Connect({ data }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(BOT); setCopied(true); setTimeout(() => setCopied(false), 2000) } catch { /* имя видно на экране */ }
  }
  return (
    <>
      <div className="ns-case"><ComboLock text={data.connected ? '77' : '00'} open={data.connected} /></div>
      <h1>Connect your gifts</h1>
      <ol className="ns-steps">
        <li><span><b>Copy the bot name</b><small>Then open Telegram Settings → Chat Automation and paste it</small></span></li>
      </ol>
      <button className="ns-copy" onClick={copy}><span>{BOT}</span><em>{copied ? 'Copied' : 'Copy'}</em></button>
      <ol className="ns-steps" start="2" style={{ counterReset: 'ns 1' }}>
        <li><span><b>Choose Only Selected Chats</b><small>Add just the Overwatch bot. Your messages stay private.</small></span></li>
        <li><span><b>Tick View Gifts and Stars</b><small>It is inside Manage Gifts and Stars. Nothing else is needed.</small></span></li>
      </ol>
      <div className="ns-check" role="status">
        <b>Checking your settings</b>
        <Check ok={data.connected} name="Bot connected" />
        <Check ok={data.can_view} name="View Gifts and Stars" />
      </div>
    </>
  )
}

const Check = ({ ok, name }) => (
  <span className={`ns-ck${ok ? ' ok' : ''}`}>
    <i>{ok && <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>}</i>
    <span>{name}</span><em>{ok ? 'Done' : 'Waiting'}</em>
  </span>
)
