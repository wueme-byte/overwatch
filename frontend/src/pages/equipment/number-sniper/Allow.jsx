import { Step } from './parts'
import { OpenSettings, Rights } from './Permit'
import usePermit from './usePermit'
import WatchEye from './WatchEye'

// Перед первой настоящей охотой: Telegram просит ещё два права. Показываем раздел, как он выглядит в Telegram,
// и честно говорим, что эти права значат.
export default function Allow() {
  const { t, dir, say, flags } = usePermit()
  return (
    <>
      <WatchEye size="mid" big="3/5" tone="shut" />
      {flags}
      <div className="ns-permit" dir={dir}>
        <div className="ns-lead">
          <h1>{t.allow}</h1>
          <p className="ns-sub ns-mid">{t.allowSub}</p>
        </div>
        <ol className="ns-steps">
          <Step n={1} now title={say(t.find)}>{say(t.way)}<OpenSettings>{t.open}</OpenSettings></Step>
          <Step n={2} now title={t.three}>{say(t.tickText)}<Rights names={t.names} need={[0, 3, 4]} leave={t.leave} /></Step>
        </ol>
        <p className="ns-sub ns-mid">{t.warn}</p>
        <p className="ns-safe" role="status">{t.wait}</p>
      </div>
    </>
  )
}
