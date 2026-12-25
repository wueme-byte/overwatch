import { Step } from './parts'
import WatchEye from './WatchEye'

// Перед первой настоящей охотой: Telegram просит два права. Называем их как в Telegram и честно говорим, что они значат.
export default function Allow() {
  return (
    <>
      <WatchEye size="mid" big="2" tone="shut" />
      <div className="ns-lead">
        <h1>Let the bot upgrade</h1>
        <p className="ns-sub ns-mid">Two switches in Telegram, only once.</p>
      </div>
      <ol className="ns-steps">
        <Step n={1} now title="Open the bot settings">In Telegram Settings tap <b>Chat Automation</b>, then <b>Manage Gifts and Stars</b>.</Step>
        <Step n={2} now title="Turn on two switches"><b>Transfer and Upgrade Gifts</b> and <b>Transfer Stars</b>.</Step>
      </ol>
      <p className="ns-sub ns-mid">Telegram will warn that a bot with these switches can also give gifts and Stars away. We only upgrade the gifts you confirm. You can turn both off after the hunt.</p>
      <p className="ns-safe" role="status">This page updates by itself</p>
    </>
  )
}
