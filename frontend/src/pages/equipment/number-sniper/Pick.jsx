import { useEffect, useState } from 'react'
import { giftNumbers } from '../../../api/numberSniper'
import ComboLock from './ComboLock'
import { eta, num } from './format'
import { GiftImg, Practice } from './parts'

// Выбор номера: набрать на замке (колёсики крутятся пальцем) или взять готовый
const TITLE = { soon: 'Soonest', same: 'All the same', famous: 'Lucky and famous', round: 'Round', row: 'In a row' }
const FRESH_MS = 20_000

export default function Pick({ gift, onNext, onChangeGift }) {
  const [info, setInfo] = useState(null)
  const [error, setError] = useState(false)
  const [text, setText] = useState('')               // цифры на замке, с нулями в начале

  useEffect(() => {
    let alive = true, timer
    const load = async () => {
      try {
        const d = await giftNumbers(gift.id)
        if (!alive) return
        setInfo(d); setError(false)
        // первый раз — самый ценный из ещё не прошедших, чтобы экран открылся не пустым
        const first = (d.groups.find(g => g.id === 'same') || d.groups[0])?.numbers[0] || d.now + 1
        setText(t => t || String(first).padStart(String(d.total).length, '0'))
      } catch { if (alive) setError(true) }
      if (alive) timer = setTimeout(load, FRESH_MS)
    }
    load()
    return () => { alive = false; clearTimeout(timer) }
  }, [gift.id])

  if (!info) return <p className="ns-sub ns-wait">{error ? 'This counter is not available right now. Trying again.' : 'Reading the counter…'}</p>

  const n = +text
  const gone = n <= info.now, over = n > info.total
  const time = eta(n - info.now, info.rate)
  const hint = () => {
    if (gone) return 'This number is already taken.'
    if (over) return `Only ${num(info.total)} exist.`
    return time ? `Comes up in ${time}.` : 'Turn the wheels or pick one below.'
  }
  return (
    <>
      <div className="ns-chosen">
        <GiftImg src={gift.img} width="56" height="56" />
        <span><b>{gift.name}</b><small>Now at #{num(info.now)}</small></span>
        <button className="ns-link" onClick={onChangeGift}>Change</button>
      </div>
      <Practice />
      <h1 className="ns-h2">Which number do you want?</h1>
      <div className="ns-case ns-dial"><ComboLock text={text} onChange={setText} /></div>
      <p className="ns-hint" role="status">
        {hint()}
      </p>
      {info.groups.map(g => (
        <div className="ns-group" key={g.id}>
          <b>{TITLE[g.id]}</b>
          <div>{g.numbers.map(x => (
            <button key={x} className={x === n ? 'on' : ''} aria-pressed={x === n} onClick={() => setText(String(x).padStart(text.length, '0'))}>{x}</button>
          ))}</div>
        </div>
      ))}
      <div className="ns-bar"><button className="ns-cta" disabled={gone || over} onClick={() => onNext(n)}>Go for #{n}</button></div>
    </>
  )
}
