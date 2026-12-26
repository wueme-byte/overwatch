import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { closeAlert, currentHunt, dismissHunt, listAlerts, numberSniperMe, stopHunt } from '../../../api/numberSniper'
import { loadPref, savePref } from '../../../lib/cloudPrefs'
import AlertSet from './AlertSet'
import AlertView from './AlertView'
import Connect from './Connect'
import Gallery from './Gallery'
import Gifts from './Gifts'
import Hunt from './Hunt'
import Limits from './Limits'
import Pick from './Pick'
import Range from './Range'
import Rules from './Rules'
import './screen.css'
import useBackButton from '../../../hooks/useBackButton'
import useNoBounce from '../../../hooks/useNoBounce'
import { INNER } from '../../../lib/backStack'
import { isAppActive } from '../../../lib/appActive'
import { loginOf } from '../../../lib/login'

/* Number Sniper (23.12.2026, макет «Снайпер номеров Overwatch»): человек ловит красивый номер,
   улучшая свои подарки. Какой экран показать, решают данные, а не история нажатий:
     Connect → Rules (один раз) → Gifts → Pick → Limits → Hunt.
   ALERT: Gifts → Pick → AlertSet → AlertView; ждать можно днями, поэтому сигналы — строками в Gifts.
   Идёт охота или итог ещё не смотрели — всегда Hunt, даже после перезапуска.
   Practice (Range) — выдуманная коллекция. Настоящая охота — у людей с data.live, остальным охота на своём
   подарке пока репетиция: счётчик настоящий, подарки и звёзды не тратятся. */

const RULES_SEEN = 'ow:ns:rules'
const POLL_MS = 3000, HUNT_MS = 1500, ALERT_MS = 2000, ALERTS_MS = 15_000

// какой экран показать: охота важнее всего, потом пристрелка, подключение, правила и выбор по шагам
function viewOf({ hunt, connected, rules, number, gift, range, gallery, alert, calling }) {
  if (hunt) return 'hunt'
  if (range) return 'range'                 // пристрелка не требует подключения
  if (!connected) return 'connect'
  if (rules) return 'rules'
  if (gallery) return 'gallery'
  if (alert) return 'alert'
  if (number) return calling ? 'alertSet' : 'limits'
  return gift ? 'pick' : 'gifts'
}

export default function NumberSniper({ initial, onData, onClose }) {
  const [data, setData] = useState(initial)
  const [offline, setOffline] = useState(false)
  const [rulesSeen, setRulesSeen] = useState(() => loadPref(RULES_SEEN, false) === true)
  const [rulesOpen, setRulesOpen] = useState(false)
  const [gift, setGift] = useState(null)               // выбранный вид подарка
  const [number, setNumber] = useState(null)           // выбранный номер → пределы
  const [range, setRange] = useState(false)            // открыта пристрелка
  const [calling, setCalling] = useState(false)        // номер выбираем для ALERT, а не для охоты
  const [alertId, setAlertId] = useState(null)         // открытый сигнал
  const [gallery, setGallery] = useState(false)        // открыта галерея пойманного
  const hunt = data.hunt, alerts = data.alerts || []
  const alert = alerts.find(a => a.id === alertId)
  const hunting = hunt?.status === 'active'
  const view = viewOf({ hunt, connected: data.can_view, rules: rulesOpen || !rulesSeen, number, gift, range, gallery, alert, calling })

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

  // ждём номера — обновляем сигналы; открыт один из них — чаще
  const waits = alerts.some(a => a.status === 'active') || Boolean(alert), every = alert ? ALERT_MS : ALERTS_MS
  const setAlerts = useCallback(f => setData(d => ({ ...d, alerts: f(d.alerts || []) })), [])
  useEffect(() => {
    if (!waits) return
    let alive = true
    const timer = setInterval(async () => {
      if (!isAppActive()) return
      try {
        const r = await listAlerts()
        if (alive) { setAlerts(() => r.items); setOffline(!r.alive) }
      } catch { if (alive) setOffline(true) }
    }, every)
    return () => { alive = false; clearInterval(timer) }
  }, [waits, every, setAlerts])
  const alertOn = a => { setAlerts(list => [a, ...list.filter(x => x.id !== a.id)]); setAlertId(a.id); setNumber(null); setGift(null) }
  const alertOff = async () => {
    try { await closeAlert(alertId) } catch { setOffline(true); return }
    setAlerts(list => list.filter(a => a.id !== alertId)); setAlertId(null)
  }

  const leave = async (request) => {                    // остановить или закрыть итог
    try { await request() } catch { setOffline(true); return }
    setHunt(null); setNumber(null)
    if (request === dismissHunt) setGift(null)
    numberSniperMe().then(update).catch(() => {})
  }
  const closeRules = () => { savePref(RULES_SEEN, true); setRulesSeen(true); setRulesOpen(false) }
  const back = () => {
    if (view === 'range') return setRange(false)
    if (view === 'gallery') return setGallery(false)
    if (view === 'alert') return setAlertId(null)
    if (view === 'limits' || view === 'alertSet') return setNumber(null)
    if (view === 'pick') return setGift(null)
    if (view === 'rules' && rulesSeen) return setRulesOpen(false)
    onData(data); onClose()
  }
  useBackButton(back, INNER)
  const box = useRef(null)
  useNoBounce(box)

  return createPortal(
    <div className="ns" ref={box} role="dialog" aria-label="Number Sniper">
      <div className="ns-in">
        <div className="ns-head">
          <button className="ns-back" aria-label="Back" onClick={back}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><polyline points="15 18 9 12 15 6" /></svg>
          </button>
          <b>{loginOf()}://NUMBER-SNIPER</b>
        </div>
        {offline && <p className="ns-warn" role="status">No connection. Trying again.</p>}
        {view === 'connect' && <Connect data={data} onRange={() => setRange(true)} />}
        {view === 'rules' && <Rules live={data.live} onDone={closeRules} />}
        {view === 'gifts' && <Gifts data={data} catches={data.caught} alerts={alerts} onAlert={setAlertId} onGallery={() => setGallery(true)} onPick={(g, call) => { setGift(g); setCalling(call) }} onRules={() => setRulesOpen(true)} onRange={() => setRange(true)} />}
        {view === 'gallery' && <Gallery items={data.caught} />}
        {view === 'range' && <Range />}
        {view === 'pick' && <Pick key={gift.id} gift={gift} live={data.live || calling} onNext={setNumber} onChangeGift={() => setGift(null)} />}
        {view === 'limits' && <Limits gift={gift} number={number} onStarted={setHunt} onGone={() => setNumber(null)} />}
        {view === 'alertSet' && <AlertSet gift={gift} number={number} onStarted={alertOn} onGone={() => setNumber(null)} />}
        {view === 'alert' && <AlertView key={alert.id} item={alert} onClose={alertOff} />}
        {view === 'hunt' && <Hunt key={hunt.id} hunt={hunt} onStop={() => leave(stopHunt)} onDone={() => leave(dismissHunt)} />}
      </div>
    </div>,
    document.body,
  )
}
