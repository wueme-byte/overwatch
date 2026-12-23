import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { giftArt, numberSniperMe } from '../../api/numberSniper'
import { loadPref, savePref } from '../../lib/cloudPrefs'
import ComboLock from './ComboLock'
import './numberSniper.css'

/* Number Sniper (23.12.2026, макет «Снайпер номеров Overwatch»). Пока три экрана, только просмотр:
     connect — человек подключает нашего бота в Telegram, экран сам видит, что уже сделано;
     rules   — пять правил, один раз перед первым входом, потом по кнопке How it works;
     gifts   — неулучшенные подарки: готовые горят, на остальные — окошко «ещё не готов».
   Выбор номера и сама охота — следующий шаг, здесь ничего не тратится. */

const BOT = '@overwatch_sniper_bot'
const RULES_SEEN = 'ow:ns:rules'
const POLL_MS = 3000

const Lock = ({ size = 24 }) => (
  <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
    <rect x="5" y="10.5" width="14" height="10" rx="2.5" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
  </svg>
)

export default function NumberSniperScreen({ initial, onData, onClose }) {
  const [data, setData] = useState(initial)
  const [offline, setOffline] = useState(false)
  const [rulesSeen, setRulesSeen] = useState(() => loadPref(RULES_SEEN, false) === true)
  const [rulesOpen, setRulesOpen] = useState(false)
  const view = !data.can_view ? 'connect' : rulesOpen || !rulesSeen ? 'rules' : 'gifts'

  // пока человек подключает бота в настройках Telegram — спрашиваем сервер раз в 3 с, иначе один раз
  useEffect(() => {
    let alive = true, timer
    const ask = async () => {
      let again = !data.can_view
      try {
        const d = await numberSniperMe()
        if (!alive) return
        setData(d); onData(d); setOffline(false)
        again = !d.can_view
      } catch { if (alive) setOffline(true) }
      if (alive && again) timer = setTimeout(ask, POLL_MS)
    }
    ask()
    return () => { alive = false; clearTimeout(timer) }
  }, [data.can_view])   // eslint-disable-line react-hooks/exhaustive-deps

  const back = view === 'rules' && rulesSeen ? () => setRulesOpen(false) : onClose
  const closeRules = () => { savePref(RULES_SEEN, true); setRulesSeen(true); setRulesOpen(false) }

  return createPortal(
    <div className="ns" role="dialog" aria-label="Number Sniper">
      <div className="ns-in">
        <div className="ns-head">
          <button className="ns-back" aria-label="Back" onClick={back}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><polyline points="15 18 9 12 15 6" /></svg>
          </button>
          <b>NUMBER SNIPER</b>
        </div>
        {offline && <p className="ns-warn">Telegram is not answering. Trying again soon.</p>}
        {view === 'connect' && <Connect data={data} />}
        {view === 'rules' && <Rules onDone={closeRules} />}
        {view === 'gifts' && <Gifts gifts={data.gifts} onRules={() => setRulesOpen(true)} />}
      </div>
    </div>,
    document.body,
  )
}

function Connect({ data }) {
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

const RULES = [
  [<span key="g" className="ns-p-gift"><i /><i /></span>, 'Glowing gifts are ready', 'Tap one to start. Dim gifts have to wait for Telegram.'],
  [<ComboLock key="r" text="77" bare />, 'Pick a number', 'Numbers go up one by one: 1, 2, 3. We wait for yours.'],
  [<span key="b" className="ns-p-bars"><i /><i /><i /><i /><i /></span>, 'Use 3 to 5 gifts', 'One aims for your number. The rest get numbers around it.'],
  [<svg key="s" width="48" height="48" viewBox="0 0 24 24" fill="#ffd25e"><path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4-5.7-3.1-5.7 3.1 1.2-6.4L2.8 9.5l6.4-.8z" /></svg>, 'Have Stars ready', 'Telegram takes Stars for each upgrade. You set the limit.'],
  [<span key="l" style={{ color: '#ff9d6b' }}><Lock size={44} /></span>, 'No undo, no promise', 'An upgraded gift stays upgraded, even if we miss.'],
]

function Rules({ onDone }) {
  return (
    <>
      <h1>Five things to know</h1>
      <div className="ns-rules">
        {RULES.map(([pic, title, text]) => (
          <div key={title}><span className="ns-pic" aria-hidden="true">{pic}</span><span><b>{title}</b><small>{text}</small></span></div>
        ))}
      </div>
      <button className="ns-cta" onClick={onDone}>Got it, show my gifts</button>
    </>
  )
}

// На замке над подарками по очереди набираются номера, за которыми охотятся
const FAMOUS = ['77777', '42069', '31337', '55555', '10000', '12345']
function Showcase() {
  const [i, setI] = useState(0)
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => setI(n => (n + 1) % FAMOUS.length), 3500)
    return () => clearInterval(t)
  }, [])
  return <div className="ns-case"><ComboLock text={FAMOUS[i]} /></div>
}

const label = g => g.name || `${g.price} ⭐ gift`

function Gifts({ gifts, onRules }) {
  const [open, setOpen] = useState(null)
  const anyReady = gifts.some(g => g.ready)
  return (
    <>
      <Showcase />
      <div className="ns-row"><h1>Your gifts</h1><button className="ns-link" onClick={onRules}>How it works</button></div>
      <p className="ns-sub">
        {!gifts.length ? 'No gifts that can be upgraded yet. Limited gifts will show up here.'
          : anyReady ? 'Tap a glowing gift to choose its number.'
            : 'None is ready yet. They light up when Telegram opens upgrades.'}
      </p>
      <div className="ns-grid">
        {gifts.map(g => (
          <button key={g.id} className={`ns-gift${g.ready ? ' ready' : ''}`} onClick={() => setOpen(g)}>
            <span className="ns-img"><img src={giftArt(g.id)} alt="" decoding="async" />{!g.ready && <Lock />}</span>
            <b>{label(g)}</b><small>{g.count}</small>
          </button>
        ))}
      </div>
      {open && <Popup gift={open} onClose={() => setOpen(null)} />}
    </>
  )
}

function Popup({ gift, onClose }) {
  useEffect(() => {
    const onKey = e => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="ns-shade" onClick={onClose}>
      <div className="ns-pop" role="alertdialog" aria-label={gift.ready ? 'Coming soon' : 'Not ready yet'} onClick={e => e.stopPropagation()}>
        <img src={giftArt(gift.id)} alt="" width="84" height="84" style={gift.ready ? undefined : { filter: 'grayscale(.8) brightness(.7)' }} />
        <b>{gift.ready ? `${label(gift)} is ready` : `${gift.name || 'This gift'} is not ready yet`}</b>
        <span>{gift.ready ? 'Choosing a number opens here soon.' : 'Telegram has not opened upgrades for this gift. We will message you when it does.'}</span>
        <button className="ns-cta" onClick={onClose} autoFocus>OK</button>
      </div>
    </div>
  )
}
