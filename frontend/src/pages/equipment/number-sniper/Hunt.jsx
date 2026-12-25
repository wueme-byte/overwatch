import '@fontsource/saira-stencil-one/latin-400.css'
import { useEffect, useRef, useState } from 'react'
import { closest, missText } from '../../../lib/landing'
import { luckOf } from '../../../lib/luckyNumber'
import EyeStage from './EyeStage'
import { eta, num } from './format'
import { feel } from './feel'
import Terminal from './Terminal'
import { useCraftLines, useWatch } from './craftLines'
import { useLanding } from './useLanding'

// Охота от начала до итога на одном экране: живой счётчик в глазу, терминал — кто какой номер забирает прямо сейчас.
// Выстрелили — наш номер вылетает из терминала в глаз (EyeStage), терминал идёт дальше.
const CLOSE = 25                       // столько номеров до цели — уже волнительно
const NO_SHOT = {
  passed: 'It went by before we could shoot.',
  failed: 'The hunt stopped on our side. Please start it again.',
}

const REAL_FAIL = {
  refused: 'Telegram refused the upgrade. Nothing was spent.',
  unsure: 'Telegram did not confirm the upgrade. Please check your gifts.',
}

// строка под итогом: сколько ушло на самом деле
function paid({ live, spent, numbers, why }) {
  if (!live) return 'Practice, nothing was spent'
  if (why === 'unsure') return 'Check your Stars in Telegram'
  return numbers.length ? `Spent ${num(spent)} Stars` : 'Nothing was spent'
}

export default function Hunt({ hunt, onStop, onDone }) {
  const [sure, setSure] = useState(false)
  const [got, setGot] = useState(null)
  const term = useRef(null)
  const { number, numbers } = hunt
  const ended = hunt.status !== 'active'
  const live = useWatch(hunt.gift_id, ended)
  const now = ended ? live?.now || 0 : hunt.now, rate = (ended && live?.rate) || hunt.rate
  const lines = useCraftLines(now, ended ? hunt : null)
  const left = Math.max(0, number - hunt.now)
  const tense = !ended && left > 0 && left <= CLOSE
  useEffect(() => { if (tense) feel.near(left) }, [tense, left])

  // наш номер и цель уже напечатаны — номер полетел
  const n = ended ? closest(number, numbers) : null
  const out = n !== null && lines.some(l => l.n === Math.max(n, number) && l.kind !== 'craft')
  if (out && !got) setGot({ id: hunt.id, n, hit: hunt.status === 'hit' })
  const phase = useLanding(got)

  const way = Math.min(100, ((hunt.now - hunt.start) / Math.max(1, number - hunt.start)) * 100)
  const time = eta(left, hunt.rate)
  const shown = phase === 'land' || phase === 'rest'     // итог уже видно
  const seen = !ended ? hunt.now : phase === 'rest' || n === null ? Math.max(now, number, ...numbers) : null    // null — ждём номер, зрачок пуст
  const word = () => {
    if (!ended) return <>{num(left)} to go to #{number}{time && <small>{time}</small>}</>
    if (n === null) return REAL_FAIL[hunt.why] || NO_SHOT[hunt.status] || NO_SHOT.failed
    if (!shown) return phase === 'fly' ? '\u00a0' : 'Shot!'      // летящий номер проходит как раз тут
    return got.hit ? <>#{number} is yours!<small>{luckOf(number) || hunt.title}</small></> : missText(number, numbers)
  }
  const mood = ended && (n === null || shown) ? (got?.hit ? ' good' : ' bad') : ''
  return (
    <>
      <EyeStage got={got} phase={phase} from={term} now={seen} big={seen === null ? '' : undefined} target={ended ? null : number}
        shot={ended && n !== null ? 1 : 0} tense={tense} fast={hunt.rate > 4} arc={ended ? 0 : 100 - way} tone={ended && n === null ? 'lost' : ''} label={`Number ${hunt.now}`} />
      <p className={`ns-word two${mood}`} role="status">{word()}</p>
      <Terminal ref={term} name={hunt.title} lines={lines} rate={rate} size="tall" />
      {ended
        ? <div className="ns-bar"><button className="ns-cta" onClick={onDone}>Hunt another number</button><p className="ns-score">{paid(hunt)}</p></div>
        : <>
          <p className="ns-sub ns-mid">You can close the app. The bot will message you.<br />{hunt.live ? `Real hunt, up to ${num(hunt.max_stars)} Stars.` : 'Practice, nothing is spent.'}</p>
          <button className="ns-key stop" onClick={() => (sure ? onStop() : setSure(true))}><span className="ns-paint">{sure ? 'Sure?' : 'Stop'}</span></button>
        </>}
    </>
  )
}
