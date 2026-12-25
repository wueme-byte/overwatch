import { useState } from 'react'
import { ALERT_TEXT, about, fill } from './alertText'
import { Step } from './parts'
import useLang from './useLang'
import WatchEye from './WatchEye'

// Один сигнал ALERT: ждём → приготовься → жми → чем кончилось. Что показать, решает сервер (status и left).
const READY = 2                        // столько номеров до цели — пора открыть подарок (как у сервера, alerts.STAGES)

export default function AlertView({ item, onClose }) {
  const { lang, dir, flags } = useLang()
  const [sure, setSure] = useState(false)
  const t = ALERT_TEXT[lang]
  const { number: n, title: g, left: k, status, got, now, start } = item
  const active = status === 'active'
  const say = text => fill(text, { n, g, k })
  const [title, sub] = !active
    ? { hit: [say(t.hit), g], miss: [fill(t.miss, { n: got }), t.missSub] }[status] || [say(t.passed), t.passedSub]
    : k === 0 ? [t.next, g] : k <= READY ? [say(t.ready), g] : [say(t.wait), t.waitSub]
  const time = active && k > READY && about(k, item.rate, lang)
  const tone = active ? '' : status === 'hit' ? 'won' : 'lost'
  const seen = status === 'hit' ? n : status === 'miss' ? got : now
  return (
    <>
      <WatchEye size="mid" now={seen} target={n} mine={got ? [got] : undefined} tone={tone} tense={active && k <= READY} burst={status === 'hit'}
        arc={active ? Math.min(100, ((now - start) / Math.max(1, n - 1 - start)) * 100) : 0} label={`Number ${seen}`} />
      {flags}
      <div className="ns-permit" dir={dir}>
        <div className="ns-lead" role="status">
          <h1 className={status === 'hit' || (active && k === 0) ? 'ns-good' : active ? '' : 'ns-bad'}>{title}</h1>
          <p className="ns-sub ns-mid">{sub}{time && <><br />{t.time} {time}</>}</p>
        </div>
        {active && (
          <ol className="ns-steps">
            <Step n={1} now={k <= READY} title={t.s1}>{say(t.s1t)}</Step>
            <Step n={2} now={k <= READY} title={t.s2}>{k === 0 ? say(t.nextSub) : t.s2t}</Step>
            {k > 0 && <Step n={3} now={k <= READY} title={t.s3}>{t.s3t}</Step>}
          </ol>
        )}
      </div>
      <div className="ns-bar" dir={dir}>
        <button className={active ? 'ns-key stop ns-wide' : 'ns-cta'} onClick={() => (sure || !active ? onClose() : setSure(true))}>{!active ? t.done : sure ? t.sure : t.stop}</button>
      </div>
    </>
  )
}
