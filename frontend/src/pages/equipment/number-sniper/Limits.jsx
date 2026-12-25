import { useEffect, useState } from 'react'
import { numberPlan, startHunt } from '../../../api/numberSniper'
import { num } from './format'
import WatchEye from './WatchEye'
import Wheel from './Wheel'

// Сколько подарков пустить: сразу видно, как меняется шанс и сколько это стоило бы
const ERROR = { busy: 'A hunt is already running.', full: 'All practice spots are taken. Try again later or use the practice range.', gone: 'This number just went by. Pick another one.', not_open: 'Upgrades are not open for this gift.' }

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
  if (!plan) return <><WatchEye tone={error ? 'shut' : 'busy'} /><p className="ns-word" role="status">{error || 'Counting your chance…'}</p></>
  const max = Math.min(gift.count, plan.chances.length)
  const p = Math.round(plan.chances[shots - 1] * 100)
  return (
    <>
      <WatchEye big={`${p}%`} arc={p} label={`${p}% chance`} />
      <p className="ns-word">chance to land #{number}</p>
      <div className="ns-wheels one"><Wheel title="Gifts per hit" value={shots} min={1} max={max} onChange={setShots} /></div>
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
