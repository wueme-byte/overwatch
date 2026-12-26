import { useEffect, useState } from 'react'
import { alertPlan, startAlert } from '../../../api/numberSniper'
import { ALERT_TEXT, about, fill } from './alertText'
import { num } from './format'
import useLang from './useLang'
import WatchEye from './WatchEye'

// ALERT: сколько ждать номер и какой шанс успеть рукой. Дальше зовёт бот — если ему можно писать человеку.
const askToWrite = () => new Promise(done => {
  const tg = window.Telegram?.WebApp
  if (!tg?.requestWriteAccess || !tg.isVersionAtLeast?.('6.9')) return done(false)
  tg.requestWriteAccess(done)
})

export default function AlertSet({ gift, number, onStarted, onGone }) {
  const { lang, dir, flags } = useLang()
  const t = ALERT_TEXT[lang]
  const [plan, setPlan] = useState(null)
  const [error, setError] = useState('')                 // код ошибки
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let alive = true
    alertPlan(gift.id, number).then(p => alive && setPlan(p)).catch(e => alive && setError(e.code || 'other'))
    return () => { alive = false }
  }, [gift.id, number])
  const until = plan?.until && new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', numberingSystem: 'latn' }).format(plan.until * 1000)
  const say = error && (t[`e_${error}`] || t.e_other)

  const start = async () => {
    setBusy(true); setError('')
    try {
      const a = await startAlert(gift.id, number, lang).catch(async e => {
        if (e.code === 'no_chat' && await askToWrite()) return startAlert(gift.id, number, lang)
        throw e
      })
      onStarted(a)
    } catch (e) {
      setError(e.code || 'other'); setBusy(false)
      if (e.code === 'gone' || e.code === 'taken') setTimeout(onGone, 2500)
    }
  }
  if (!plan) return <><WatchEye tone={error ? 'shut' : 'busy'} /><p className="ns-word" role="status" dir={dir}>{say || '…'}</p></>
  return (
    <>
      <WatchEye size="mid" now={plan.now} target={number} tone={plan.now ? '' : 'busy'} label={`Number ${plan.now}`} />
      {flags}
      <div className="ns-permit" dir={dir}>
        <div className="ns-lead"><h1>{fill(t.ask, { n: number })}</h1><p className="ns-sub ns-mid"><b><bdi>{gift.name}</bdi></b><br />{t.askSub}</p></div>
        <dl className="ns-sum">
          <div><dt>{t.left}</dt><dd>{num(plan.left)}</dd></div>
          <div><dt>{t.time}</dt><dd>{about(plan.left, plan.rate, lang) || t.unknown}</dd></div>
          <div><dt>{t.price}</dt><dd>{num(plan.price)} ⭐</dd></div>
          {until && <div><dt>{fill(t.falls, { k: num(plan.floor) })}</dt><dd>{until}</dd></div>}
          <div><dt>{t.chance}</dt><dd className={`ns-ch-${plan.chance}`}>{t[plan.chance]}</dd></div>
        </dl>
        {gift.count === 0 && <p className="ns-warn">{t.noGift}</p>}
        <p className="ns-sub ns-mid">{plan.chance === 'low' && <>{t.lowNote} </>}{t.risk}</p>
      </div>
      <div className="ns-bar" dir={dir}>
        {error && <p className="ns-warn" role="alert">{say}</p>}
        <button className="ns-cta" disabled={busy} onClick={start}>{busy ? t.going : t.go}</button>
        <p className="ns-score">{t.free}</p>
      </div>
    </>
  )
}
