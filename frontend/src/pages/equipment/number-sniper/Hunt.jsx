import { useState } from 'react'
import ComboLock from './ComboLock'
import { eta, num } from './format'
import { Practice } from './parts'

// Охота идёт: замок показывает живой счётчик. Далеко — полоса пути, рядом — лесенка последних номеров
const LADDER = 8

// чей это номер на лесенке: [класс, подпись]
function stepOf(n, { number, now, shots }) {
  if (n === number) return ['goal', 'Target']
  if (n === now) return ['now', 'Now']
  return n > number - shots ? ['yours', 'Your gift'] : ['', 'Someone else']
}

function Step({ n, hunt }) {
  const [cls, text] = stepOf(n, hunt)
  return <li className={cls}><b>{n}</b><span>{text}</span></li>
}

export default function Hunt({ hunt, onStop }) {
  const [sure, setSure] = useState(false)
  const left = Math.max(0, hunt.number - hunt.now)
  const way = Math.min(100, ((hunt.now - hunt.start) / Math.max(1, hunt.number - hunt.start)) * 100)
  const time = eta(left, hunt.rate)
  return (
    <>
      <p className="ns-at">{hunt.title} is at</p>
      <div className="ns-case ns-live"><ComboLock text={String(hunt.now)} /></div>
      <div className="ns-left" role="status"><b>{num(left)}</b> {left === 1 ? 'number' : 'numbers'} to go{time && <small>{time}</small>}</div>
      <Practice />
      {left > LADDER ? (
        <div className="ns-way">
          <span style={{ '--way': `${Math.max(2, way)}%` }}><i /></span>
          <div><small>#{num(hunt.start)}</small><b>#{num(hunt.number)}</b></div>
        </div>
      ) : (
        <ol className="ns-ladder">
          {Array.from({ length: left + 1 }, (_, i) => hunt.number - i).map(n => (
            <Step key={n} n={n} hunt={hunt} />
          ))}
        </ol>
      )}
      <p className="ns-sub ns-mid">You can close the app. The bot will message you.</p>
      <button className="ns-ghost" onClick={() => (sure ? onStop() : setSure(true))}>{sure ? 'Tap again to stop' : 'Stop'}</button>
    </>
  )
}
