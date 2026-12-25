import { useEffect, useState } from 'react'
import { numberPlan, startHunt, startLiveHunt } from '../../../api/numberSniper'
import { isAppActive } from '../../../lib/appActive'
import Allow from './Allow'
import { num } from './format'
import { Pop } from './parts'
import WatchEye from './WatchEye'
import Shots from './Shots'

// Сколько подарков пустить: сразу видно, как меняется шанс и сколько это стоит. plan.live есть — охота настоящая:
// сначала разрешения (Allow), потом отдельное подтверждение; сервер не потратит больше показанного здесь.
const RIGHTS_MS = 3000
const ERROR = {
  busy: 'A hunt is already running.', full: 'All spots are taken. Try again later or use the practice range.',
  gone: 'This number just went by. Pick another one.', not_open: 'Upgrades are not open for this gift.',
  taken: 'Someone on Overwatch is already hunting this number. Pick another one.',
  few_gifts: 'You no longer have that many gifts ready.', price: 'The price has changed. Check it and start again.',
  stars: 'Not enough Stars on your account.', rights: 'The bot lost its permission. Turn it on again.',
}
const gifts = n => `${n} ${n === 1 ? 'gift' : 'gifts'}`

export default function Limits({ gift, number, onStarted, onGone }) {
  const [plan, setPlan] = useState(null)
  const [wanted, setWanted] = useState(5)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [sure, setSure] = useState(false)
  const [asked, setAsked] = useState(0)                  // перечитать план: цена, звёзды или права изменились
  const waiting = plan?.live?.allowed === false          // человек сейчас включает права в Telegram
  useEffect(() => {
    let alive = true
    const ask = () => numberPlan(gift.id, number).then(p => alive && setPlan(p))
    ask().catch(e => alive && setError(ERROR[e.code] || 'No connection. Go back and try again.'))
    const timer = waiting && setInterval(() => { if (isAppActive()) ask().catch(() => {}) }, RIGHTS_MS)
    return () => { alive = false; clearInterval(timer) }
  }, [gift.id, number, waiting, asked])

  if (!plan) return <><WatchEye tone={error ? 'shut' : 'busy'} /><p className="ns-word" role="status">{error || 'Counting your chance…'}</p></>
  if (waiting) return <Allow />
  const { live, price } = plan
  const max = Math.min(live ? live.count : gift.count, plan.chances.length)
  if (!max) return <><WatchEye tone="shut" /><p className="ns-word" role="status">{ERROR.few_gifts}</p></>
  const shots = Math.min(wanted, max), cost = price * shots
  const p = Math.round(plan.chances[shots - 1] * 100)
  const short = live && cost > live.stars

  const start = async () => {
    setBusy(true); setError(''); setSure(false)
    try { onStarted(await (live ? startLiveHunt(gift.id, number, shots, price) : startHunt(gift.id, number, shots))) } catch (e) {
      setError(ERROR[e.code] || 'The sniper is resting. Try again in a minute.')
      if (e.code === 'gone' || e.code === 'taken') setTimeout(onGone, 1800)
      else setAsked(n => n + 1)
      setBusy(false)
    }
  }
  return (
    <>
      <WatchEye big={`${p}%`} arc={p} label={`${p}% chance`} />
      <p className="ns-word">chance to land #{number}</p>
      <Shots value={shots} max={max} onChange={setWanted} />
      <dl className="ns-sum">
        <div><dt>Upgrade price</dt><dd>{num(price)} Stars each</dd></div>
        <div><dt>{live ? 'You spend at most' : 'A real hunt would cost up to'}</dt><dd>{num(cost)} Stars</dd></div>
        {live
          ? <div><dt>You have</dt><dd className={short ? 'bad' : 'good'}>{num(live.stars)} Stars</dd></div>
          : <div><dt>You pay now</dt><dd className="good">Nothing</dd></div>}
      </dl>
      {error && <p className="ns-warn" role="alert">{error}</p>}
      <button className="ns-cta" disabled={busy || short} onClick={live ? () => setSure(true) : start}>
        {busy ? 'Starting…' : short ? 'Not enough Stars' : live ? 'Start real hunt' : 'Start practice'}
      </button>
      {sure && <Pop img={gift.img[0]} title={`Hunt #${number} for real?`} close="Not yet" action="Yes, start" onAction={start} onClose={() => setSure(false)}
        text={`We upgrade up to ${gifts(shots)} on your account for up to ${num(cost)} Stars. It cannot be undone, even if we miss the number.`} />}
    </>
  )
}
