import { useEffect, useState } from 'react'
import { fetchListings } from '../../api/listings'
import BackdropPick from './BackdropPick'

// Поле «Какие фоны» в Under model (27.12.2026): фоны коллекции — тот же ответ, что при её открытии в Search.
// Ничего не выбрано — любой фон, поэтому, пока список грузится, запуск не держим
export default function BackdropPicker({ collection, value, onChange, text }) {
  const [state, setState] = useState({ all: [], failed: false, done: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchListings({ collection, page: 1, pageSize: 1 })
      .then(r => alive && setState({ all: r.backdrops || [], failed: !r.backdrops?.length, done: true }))
      .catch(() => alive && setState({ all: [], failed: true, done: true }))
    return () => { alive = false }
  }, [collection, attempt])

  if (!collection) return <span className="eq-hint">{text.pickFirst}</span>
  if (state.failed) return <button className="stk-chip eq-again" onClick={() => { setState(s => ({ ...s, failed: false, done: false })); setAttempt(a => a + 1) }}>{text.retry}</button>
  return <BackdropPick all={state.all} value={value} onChange={onChange} loading={!state.done} text={text} />
}
