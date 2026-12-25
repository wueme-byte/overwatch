import { useEffect, useRef, useState } from 'react'
import { arm, LAST, newDrop, tick } from '../../../lib/dropSim'
import { bestEarly, hitChance } from '../../../lib/sniperRange'
import { loadPref, savePref } from '../../../lib/cloudPrefs'
import { isAppActive } from '../../../lib/appActive'
import Keypad from './Keypad'
import { closest, missText } from '../../../lib/landing'
import EyeStage from './EyeStage'
import { useLanding } from './useLanding'
import { keepCatch, RANGE_GIFT } from './catches'
import { feel } from './feel'
import Terminal from './Terminal'

// Пристрелка (25.12.2026): в терминале идёт выдуманный выпуск с #1. Вписал номер, взвёл — видно момент
// выстрела и кому что досталось. Работает всегда: и когда улучшения закрыты, и когда Telegram молчит.
const SAVED = 'ow:ns:range'             // помним только последний номер
// Условия одни и те же (просьба владельца 25.12.2026: без ползунков) — толпа охотников, момент выбираем сами
const RATE = 5, HEAT = 0.95, SHOTS = 4   // номеров в секунду; как часто номер уводят из-под носа; подарков в очереди
const EARLY = bestEarly({ shots: SHOTS, rate: RATE, heat: HEAT })
const CHANCE = Math.round(hitChance({ early: EARLY, shots: SHOTS, rate: RATE, heat: HEAT }) * 100)
const TICK_MS = 60
const FIRST = 2                        // #1 выходит раньше, чем успеть выстрелить
const CLOSE = 12                       // столько номеров до цели — уже волнительно

function savedTarget() {                               // старое или битое значение не должно сломать экран
  const v = loadPref(SAVED, null)?.target
  return Number.isInteger(v) && v >= FIRST && v <= LAST ? v : 0      // 0 — номер ещё не набран
}

export default function Range() {
  const [target, setTarget] = useState(savedTarget)
  const [score, setScore] = useState({ hits: 0, shots: 0, streak: 0 })
  const [got, setGot] = useState(null)                  // наш номер, который летит в глаз
  const phase = useLanding(got)
  const term = useRef(null), sent = useRef(0)
  const drop = useRef(null)
  const [view, setView] = useState(newDrop)              // снимок выпуска для экрана

  useEffect(() => {
    const s = drop.current ??= newDrop()
    let before = performance.now()
    const timer = setInterval(() => {
      const t = performance.now(), dt = Math.min(0.5, (t - before) / 1000)
      before = t
      if (!isAppActive()) return
      const had = s.result, id = s.id, fired = s.shots
      tick(s, dt, RATE)
      if (s.id === id) return
      setView({ ...s })
      if (s.shots !== fired) feel.shot()
      else if (s.aim && s.aim.target - s.n <= CLOSE) feel.near(s.aim.target - s.n)
      if (s.result && s.result !== had) {
        const { hit, target: number } = s.result
        setScore(x => ({ hits: x.hits + hit, shots: x.shots + 1, streak: hit ? x.streak + 1 : 0 }))
        if (hit) keepCatch(number)
      }
      // цель и наш ближайший номер уже напечатаны — он вылетает из терминала
      const mine = (s.landing || s.result)?.mine, goal = (s.aim || s.result)?.target
      const best = mine && closest(goal, mine)
      if (mine && sent.current !== s.shots && s.n >= Math.max(goal, best)) {
        sent.current = s.shots
        setGot({ id: s.shots, n: best, hit: best === goal })
      }
    }, TICK_MS)
    return () => clearInterval(timer)
  }, [])

  const { n, aim, landing, result, shots: fired } = view
  const done = !aim && result
  const ready = target >= FIRST
  const word = () => {
    if (phase === 'fly') return '\u00a0'                  // летящий номер проходит как раз тут
    if (landing) return 'Shot!'
    if (aim) return `${Math.max(0, aim.target - n)} to go`
    if (result) return result.hit ? `#${result.target} is yours!` : missText(result.target, result.mine)
    return ready ? `${CHANCE}% chance to land it` : 'Type the number you want'
  }
  const shootAt = () => { if (arm(drop.current, { target, shots: SHOTS, early: EARLY, rate: RATE, heat: HEAT })) { setGot(null); setView({ ...drop.current }) } }
  const pick = x => { setTarget(x); savePref(SAVED, { target: x }); drop.current.result = null; setGot(null); setView({ ...drop.current }) }
  // дуга: взвели — полная, дошли до цели — пустая
  const arc = aim ? Math.max(0, aim.target - n) / Math.max(1, aim.target - view.from) * 100 : 0
  return (
    <>
      <EyeStage size="mid" got={got} phase={phase} from={term} now={n} target={aim?.target ?? (done || !ready ? null : target)} mine={landing?.mine}
        tense={!!aim && aim.target - n <= CLOSE} fast={!landing} shot={fired} arc={arc} label={`Number ${n}`} />
      <p className={`ns-word${done && phase !== 'fly' ? (done.hit ? ' good' : ' bad') : ''}`} role="status">{word()}</p>
      <Terminal ref={term} name={RANGE_GIFT.title} lines={view.lines} rate={RATE} />
      <div className="ns-bar">
        <Keypad value={target} max={LAST} round={fired} locked={!!aim} ready={ready} go={aim ? 'Hunting' : 'Hunt'} onChange={pick} onGo={shootAt} />
        <p className="ns-score">{score.shots > 0 ? `${score.hits} of ${score.shots} landed${score.streak > 1 ? `, ${score.streak} in a row` : ''}. ` : ''}Practice, nothing is spent</p>
      </div>
    </>
  )
}
