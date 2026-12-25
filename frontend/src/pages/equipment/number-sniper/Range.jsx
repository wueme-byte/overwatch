import { useEffect, useMemo, useRef, useState } from 'react'
import { arm, LAST, newDrop, tick } from '../../../lib/dropSim'
import { bestEarly, hitChance, MAX_EARLY, MAX_SHOTS } from '../../../lib/sniperRange'
import { loadPref, savePref } from '../../../lib/cloudPrefs'
import { isAppActive } from '../../../lib/appActive'
import Keypad from './Keypad'
import { closest, missText } from '../../../lib/landing'
import EyeStage from './EyeStage'
import { useLanding } from './useLanding'
import { keepCatch, RANGE_GIFT } from './catches'
import { feel } from './feel'
import Wheel from './Wheel'
import Terminal from './Terminal'

// Пристрелка (25.12.2026): в терминале идёт выдуманный выпуск с #1. Вписал номер, взвёл — видно момент
// выстрела и кому что досталось. Работает всегда: и когда улучшения закрыты, и когда Telegram молчит.
const SAVED = 'ow:ns:range'
const START = { rate: 5, heat: 0.95, shots: 4, early: null }      // early null — сам; target 0 — номер ещё не набран
const SPEED = [[1, 'Calm'], [5, 'Busy'], [20, 'Rush']]              // номеров в секунду
const RIVALS = [[0.1, 'None'], [0.6, 'Some'], [0.95, 'Crowd']]    // как часто номер уводят из-под носа
const at = (list, v) => list.findIndex(([x]) => x === v)
const TICK_MS = 60
const FIRST = 2                        // #1 выходит раньше, чем успеть выстрелить
const CLOSE = 12                       // столько номеров до цели — уже волнительно
const MORE = 2                         // промах — предлагаем пустить на столько подарков больше

const one = (list, v, other) => (list.some(([x]) => x === v) ? v : other)
function saved() {                                     // старое или битое значение не должно сломать экран
  const s = loadPref(SAVED, null) || {}
  const whole = (v, min, max) => Number.isInteger(v) && v >= min && v <= max
  return {
    rate: one(SPEED, s.rate, START.rate), heat: one(RIVALS, s.heat, START.heat),
    shots: whole(s.shots, 1, MAX_SHOTS) ? s.shots : START.shots,
    early: whole(s.early, 0, MAX_EARLY) ? s.early : null, target: whole(s.target, 0, LAST) ? s.target : 0,
  }
}

export default function Range() {
  const [set, setSet] = useState(saved)
  const [score, setScore] = useState({ hits: 0, shots: 0, streak: 0 })
  const [got, setGot] = useState(null)                  // наш номер, который летит в глаз
  const phase = useLanding(got)
  const term = useRef(null), sent = useRef(0)
  const drop = useRef(null)
  const [view, setView] = useState(newDrop)              // снимок выпуска для экрана
  const { rate, heat, shots, target } = set
  const auto = useMemo(() => bestEarly({ shots, rate, heat }), [shots, rate, heat])
  const early = set.early ?? auto
  const chance = Math.round(hitChance({ early, shots, rate, heat }) * 100)
  const change = part => setSet(s => { const n = { ...s, ...part }; savePref(SAVED, n); return n })

  useEffect(() => {
    const s = drop.current ??= newDrop()
    let before = performance.now()
    const timer = setInterval(() => {
      const t = performance.now(), dt = Math.min(0.5, (t - before) / 1000)
      before = t
      if (!isAppActive()) return
      const had = s.result, id = s.id, fired = s.shots
      tick(s, dt, rate)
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
  }, [rate])

  const { n, aim, landing, result, shots: fired } = view
  const done = !aim && result
  const ready = target >= FIRST
  const word = () => {
    if (phase === 'fly') return '\u00a0'                  // летящий номер проходит как раз тут
    if (landing) return 'Shot!'
    if (aim) return `${Math.max(0, aim.target - n)} to go`
    if (result) return result.hit ? `#${result.target} is yours!` : missText(result.target, result.mine)
    return ready ? `${chance}% chance to land it` : 'Type the number you want'
  }
  const shootAt = () => { if (arm(drop.current, { target, shots, early, rate, heat })) { setGot(null); setView({ ...drop.current }) } }
  const more = Math.min(MAX_SHOTS, shots + MORE)
  const better = done && !done.hit && more > shots ? Math.round(hitChance({ early: bestEarly({ shots: more, rate, heat }), shots: more, rate, heat }) * 100) : 0
  const pick = x => { change({ target: x }); drop.current.result = null; setGot(null); setView({ ...drop.current }) }
  // дуга: взвели — полная, дошли до цели — пустая
  const arc = aim ? Math.max(0, aim.target - n) / Math.max(1, aim.target - view.from) * 100 : 0
  return (
    <>
      <EyeStage size="mid" got={got} phase={phase} from={term} now={n} target={aim?.target ?? (done || !ready ? null : target)} mine={landing?.mine}
        tense={!!aim && aim.target - n <= CLOSE} fast={rate > 4 && !landing} shot={fired} arc={arc} label={`Number ${n}`} />
      <p className={`ns-word${done && phase !== 'fly' ? (done.hit ? ' good' : ' bad') : ''}`} role="status">{word()}</p>
      <Terminal ref={term} name={RANGE_GIFT.title} lines={view.lines} rate={rate} size="low" />
      <fieldset className="ns-set" disabled={!!aim}>
        {better > chance && phase !== 'fly' && <button className="ns-link ns-best" onClick={() => change({ shots: more, early: null })}>Try {more} gifts: {better}% chance</button>}
        <div className="ns-wheels">
          <Wheel title="Speed" value={at(SPEED, rate)} show={SPEED[at(SPEED, rate)][1]} min={0} max={2} onChange={i => change({ rate: SPEED[i][0] })} />
          <Wheel title="Rivals" value={at(RIVALS, heat)} show={RIVALS[at(RIVALS, heat)][1]} min={0} max={2} onChange={i => change({ heat: RIVALS[i][0] })} />
          <Wheel title="Gifts" value={shots} min={1} max={MAX_SHOTS} onChange={v => change({ shots: v })} />
          <Wheel title="Shoot early" value={early} min={0} max={MAX_EARLY} onChange={v => change({ early: v })} />
        </div>
        {set.early !== null && set.early !== auto && <button className="ns-link ns-best" onClick={() => change({ early: null })}>Shoot {auto} early for the best chance</button>}
      </fieldset>
      <div className="ns-bar">
        <Keypad value={target} max={LAST} round={fired} locked={!!aim} ready={ready} go={aim ? 'Hunting' : 'Hunt'} onChange={pick} onGo={shootAt} />
        <p className="ns-score">{score.shots > 0 ? `${score.hits} of ${score.shots} landed${score.streak > 1 ? `, ${score.streak} in a row` : ''}. ` : ''}Practice, nothing is spent</p>
      </div>
    </>
  )
}
