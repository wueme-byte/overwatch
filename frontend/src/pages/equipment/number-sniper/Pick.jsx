import { useEffect, useState } from 'react'
import { giftNumbers } from '../../../api/numberSniper'
import Keypad from './Keypad'
import { eta, num } from './format'
import { GiftImg } from './parts'
import WatchEye from './WatchEye'
import Terminal from './Terminal'
import { useCraftLines, useWatch } from './craftLines'

// Выбор номера: человек сам набирает его на клавиатуре; готовых номеров не предлагаем (решение владельца)
const FRESH_MS = 20_000

export default function Pick({ gift, live: real, onNext, onChangeGift }) {
  const [info, setInfo] = useState(null)
  const [error, setError] = useState(false)
  const [n, setN] = useState(0)                      // набранный номер, 0 — ещё ничего

  useEffect(() => {
    let alive = true, timer
    const load = async () => {
      try {
        const d = await giftNumbers(gift.id)
        if (!alive) return
        setInfo(d); setError(false)
      } catch { if (alive) setError(true) }
      if (alive) timer = setTimeout(load, FRESH_MS)
    }
    load()
    return () => { alive = false; clearTimeout(timer) }
  }, [gift.id])

  const live = useWatch(gift.id)
  const lines = useCraftLines(live?.live ? live.now : 0, null, info?.now === 0 && !live?.now)

  if (!info) return (
    <>
      <WatchEye tone={error ? 'shut' : 'busy'} />
      <p className="ns-word" role="status">{error ? 'No signal from this counter' : 'Reading the counter…'}</p>
      {error && <p className="ns-sub ns-mid">Trying again on our own. You can also pick another collection.</p>}
      {error && <button className="ns-key other" onClick={onChangeGift}>Pick another</button>}
    </>
  )

  const now = Math.max(info.now, live?.now || 0), rate = live?.rate || info.rate
  const gone = n <= now, over = n > info.total       // тираж мог быть меньше, чем успели набрать
  const time = eta(n - now, rate)
  const hint = () => {
    if (!now && !n) return 'Type the number you want'
    if (gone) return `Type a number above #${num(now)}`
    if (over) return `Only ${num(info.total)} exist`
    return time ? `Comes up in ${time}` : now ? 'Nobody is upgrading right now' : 'Waiting for the first upgrade'
  }
  return (
    <>
      <div className="ns-chosen">
        <GiftImg src={gift.img} width="56" height="56" />
        <span><b>{gift.name}</b><small>{now ? `Now at #${num(now)}` : 'No numbers out yet'}</small></span>
        <button className="ns-link" onClick={onChangeGift}>Change</button>
      </div>
      <WatchEye size="mid" now={now} target={gone || over ? null : n} fast={rate > 4} tone={now ? '' : 'busy'} label={now ? `Number ${now}` : 'No numbers yet'} />
      <p className="ns-word" role="status">{hint()}</p>
      <Terminal name={gift.name} lines={lines} rate={rate} size="low" />
      <div className="ns-bar">
        <Keypad value={n} max={info.total} ready={!gone && !over} go="Go" onChange={setN} onGo={() => onNext(n)} />
        <p className="ns-score">{real ? 'Nothing is spent yet' : 'Practice, nothing is spent'}</p>
      </div>
    </>
  )
}
