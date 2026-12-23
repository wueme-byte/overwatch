import { useEffect, useState } from 'react'
import { numberPlan, startHunt } from '../../../api/numberSniper'
import { num } from './format'
import { Practice } from './parts'

// Сколько подарков пустить: сразу видно, как меняется шанс и сколько это стоило бы
const ERROR = { busy: 'A hunt is already running.', gone: 'This number just went by. Pick another one.', not_open: 'Upgrades are not open for this gift.' }

export default function Limits({ gift, number, onStarted, onGone }) {
  const [plan, setPlan] = useState(null)
  const [shots, setShots] = useState(Math.min(5, gift.count))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let alive = true
    numberPlan(gift.id, number).then(p => alive && setPlan(p)).catch(e => alive && setError(ERROR[e.code] || 'No connection. Go back and try again.'))
    return () => { alive = false }
  }, [gift.id, number])

  const start = async () => {
    setBusy(true); setError('')
    try { onStarted(await startHunt(gift.id, number, shots)) } catch (e) {
      setError(ERROR[e.code] || 'The sniper is resting. Try again in a minute.')
      if (e.code === 'gone') setTimeout(onGone, 1800)
      setBusy(false)
    }
  }
  if (!plan) return <p className="ns-sub ns-wait">{error || 'Counting your chance…'}</p>
  const max = Math.min(gift.count, plan.chances.length)
  const p = Math.round(plan.chances[shots - 1] * 100)
  return (
    <>
      <div className="ns-ring">
        <svg aria-hidden="true" viewBox="0 0 272 272" fill="none">
          <circle cx="136" cy="136" r="122" stroke="#0e2f2a" strokeWidth="14" />
          <circle cx="136" cy="136" r="122" stroke="#2ee6c8" strokeWidth="14" pathLength="100" strokeDasharray="100" strokeDashoffset={100 - p} transform="rotate(-90 136 136)" />
        </svg>
        <span role="status"><b>{p}%</b><small>chance to land</small><em>#{number}</em></span>
      </div>
      <Practice />
      <div className="ns-count">
        <button aria-label="Fewer gifts" disabled={shots <= 1} onClick={() => setShots(s => s - 1)}>−</button>
        <span><b>{shots}</b><small>{shots === 1 ? 'gift' : 'gifts'} to use</small></span>
        <button aria-label="More gifts" disabled={shots >= max} onClick={() => setShots(s => s + 1)}>+</button>
      </div>
      <dl className="ns-sum">
        <div><dt>Upgrade price</dt><dd>{num(plan.price)} Stars each</dd></div>
        <div><dt>A real hunt would cost up to</dt><dd>{num(plan.price * shots)} Stars</dd></div>
        <div><dt>You pay now</dt><dd className="good">Nothing</dd></div>
      </dl>
      {error && <p className="ns-warn" role="alert">{error}</p>}
      <button className="ns-cta" disabled={busy} onClick={start}>{busy ? 'Starting…' : 'Start practice'}</button>
    </>
  )
}
