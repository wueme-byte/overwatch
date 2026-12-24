import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { currentHunt, dismissHunt, numberSniperMe, stopHunt } from '../../../api/numberSniper'
import { loadPref, savePref } from '../../../lib/cloudPrefs'
import Connect from './Connect'
import Gifts from './Gifts'
import Hunt from './Hunt'
import Limits from './Limits'
import Pick from './Pick'
import Result from './Result'
import Rules from './Rules'
import './screen.css'
import useBackButton from '../../../hooks/useBackButton'
import { INNER } from '../../../lib/backStack'
import { isAppActive } from '../../../lib/appActive'

/* Number Sniper (23.12.2026, макет «Снайпер номеров Overwatch»): человек ловит красивый номер,
   улучшая свои подарки. Какой экран показать, решают данные, а не история нажатий:
     Connect → Rules (один раз) → Gifts → Pick → Limits → Hunt → Result.
   Идёт охота — всегда Hunt, закончилась и итог не смотрели — Result, даже после перезапуска.
   Пока все охоты — репетиция: счётчик настоящий, подарки и звёзды не тратятся. */

const RULES_SEEN = 'ow:ns:rules'
const POLL_MS = 3000, HUNT_MS = 1500

// какой экран показать: охота важнее всего, потом подключение, правила и выбор по шагам
function viewOf({ hunt, connected, rules, number, gift }) {
  if (hunt) return hunt.status === 'active' ? 'hunt' : 'result'
  if (!connected) return 'connect'
  if (rules) return 'rules'
  if (number) return 'limits'
  return gift ? 'pick' : 'gifts'
}

export default function NumberSniper({ initial, onData, onClose }) {
  const [data, setData] = useState(initial)
  const [offline, setOffline] = useState(false)
  const [rulesSeen, setRulesSeen] = useState(() => loadPref(RULES_SEEN, false) === true)
  const [rulesOpen, setRulesOpen] = useState(false)
  const [gift, setGift] = useState(null)               // выбранный вид подарка
  const [number, setNumber] = useState(null)           // выбранный номер → пределы
  const hunt = data.hunt
  const hunting = hunt?.status === 'active'
  const view = viewOf({ hunt, connected: data.can_view, rules: rulesOpen || !rulesSeen, number, gift })

  const update = useCallback(d => { setData(d); onData(d) }, [onData])
  const setHunt = useCallback(h => setData(d => ({ ...d, hunt: h })), [])

  // пока человек подключает бота в настройках Telegram — спрашиваем раз в 3 с, иначе один раз
  useEffect(() => {
    let alive = true, timer
    const ask = async () => {
      let again = !data.can_view
      if (!isAppActive()) { timer = setTimeout(ask, POLL_MS); return }     // свёрнуто — ждём следующий ход
      try {
        const d = await numberSniperMe()
        if (!alive) return
        update(d); setOffline(false)
        again = !d.can_view
      } catch { if (alive) setOffline(true) }
      if (alive && again) timer = setTimeout(ask, POLL_MS)
    }
    ask()
    return () => { alive = false; clearTimeout(timer) }
  }, [data.can_view, update])

  // идёт охота — следим за счётчиком
  useEffect(() => {
    if (!hunting) return
    let alive = true, timer
    const ask = async () => {
      if (!isAppActive()) { timer = setTimeout(ask, HUNT_MS); return }
      try {
        const r = await currentHunt()
        if (!alive) return
        setHunt(r.hunt); setOffline(!r.alive)
      } catch { if (alive) setOffline(true) }
      if (alive) timer = setTimeout(ask, HUNT_MS)
    }
    timer = setTimeout(ask, HUNT_MS)
    return () => { alive = false; clearTimeout(timer) }
  }, [hunting, setHunt])

  const leave = async (request) => {                    // остановить или закрыть итог
    try { await request() } catch { setOffline(true); return }
    setHunt(null); setNumber(null)
    if (request === dismissHunt) setGift(null)
    numberSniperMe().then(update).catch(() => {})
  }
  const closeRules = () => { savePref(RULES_SEEN, true); setRulesSeen(true); setRulesOpen(false) }
  const back = () => {
    if (view === 'limits') return setNumber(null)
    if (view === 'pick') return setGift(null)
    if (view === 'rules' && rulesSeen) return setRulesOpen(false)
    onData(data); onClose()
  }
  useBackButton(back, INNER)

  return createPortal(
    <div className="ns" role="dialog" aria-label="Number Sniper">
      <div className="ns-in">
        <div className="ns-head">
          <button className="ns-back" aria-label="Back" onClick={back}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><polyline points="15 18 9 12 15 6" /></svg>
          </button>
          <b>NUMBER SNIPER</b>
        </div>
        {offline && <p className="ns-warn" role="status">No connection. Trying again.</p>}
        {view === 'connect' && <Connect data={data} />}
        {view === 'rules' && <Rules onDone={closeRules} />}
        {view === 'gifts' && <Gifts data={data} onPick={setGift} onRules={() => setRulesOpen(true)} />}
        {view === 'pick' && <Pick key={gift.id} gift={gift} onNext={setNumber} onChangeGift={() => setGift(null)} />}
        {view === 'limits' && <Limits gift={gift} number={number} onStarted={setHunt} onGone={() => setNumber(null)} />}
        {view === 'hunt' && <Hunt hunt={hunt} onStop={() => leave(stopHunt)} />}
        {view === 'result' && <Result hunt={hunt} onDone={() => leave(dismissHunt)} />}
      </div>
    </div>,
    document.body,
  )
}
