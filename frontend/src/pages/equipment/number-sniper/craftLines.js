import { useEffect, useRef, useState } from 'react'
import { watchGift } from '../../../api/numberSniper'
import { isAppActive } from '../../../lib/appActive'

// Живой счётчик → строки терминала (Terminal.jsx)
const SHOW = 40, STEP_MS = 90, WATCH_MS = 1000, SPREAD = 30
const IDLE_MS = 3000, IDLE = ['research is running', 'no upgrades yet', 'waiting for the first one']      // коллекцию открыли, номеров ещё нет

/** Снайпер следит за коллекцией, пока экран открыт: { now, rate, live } раз в секунду. on = false — не спрашиваем. */
export function useWatch(giftId, on = true) {
  const [live, setLive] = useState(null)
  useEffect(() => {
    if (!on) return
    let alive = true, timer
    const ask = async () => {
      if (isAppActive()) {
        try { const r = await watchGift(giftId); if (alive) setLive(r) } catch { /* на экране остаётся прежний счётчик */ }
      }
      if (alive) timer = setTimeout(ask, WATCH_MS)
    }
    ask()
    return () => { alive = false; clearTimeout(timer) }
  }, [giftId, on])
  return live
}

// Конец охоты: выстрел, кому достались номера вокруг цели, итог
function endLines({ number, numbers, shots, ended, status }) {
  const at = (ended || 0) * 1000 || undefined
  if (!numbers.length) return [{ at, kind: 'fail', text: status === 'passed' ? `#${number} went by` : 'hunt stopped' }]
  const kind = n => (numbers.includes(n) ? (n === number ? 'hit' : 'mine') : n === number ? 'lost' : 'craft')
  const all = [...new Set([number, ...numbers])].sort((a, b) => a - b), from = all[0], to = all.at(-1)
  const list = to - from < SPREAD ? Array.from({ length: to - from + 1 }, (_, i) => from + i) : all
  return [
    { at, kind: 'shot', text: `shot, ${shots} ${shots === 1 ? 'gift' : 'gifts'}` },
    ...list.map(n => ({ at, kind: kind(n), n })),
    status === 'hit' ? { at, kind: 'won', text: `#${number} caught!` } : { at, kind: 'fail', text: `#${number} missed` },
  ]
}

/** Строки по живому счётчику: был 100, стал 104 — выходят #101…#104, растянуто, а не пачкой.
    end — законченная охота: один раз печатаем её конец, дальше снова живой счётчик.
    idle — ещё никто ничего не улучшил: раз в IDLE_MS пишем, что ждём первого. */
export function useCraftLines(now, end = null, idle = false) {
  const [lines, setLines] = useState([])
  const s = useRef({ last: 0, queue: [], id: 0, ended: false })
  useEffect(() => {
    const c = s.current
    const line = l => ({ id: ++c.id, ...l })
    if (end && !c.ended) {
      c.ended = true
      const first = Math.min(end.number, ...end.numbers)      // номера, что вышли между последним вопросом и выстрелом
      if (c.last && first - c.last < SHOW) for (let n = c.last + 1; n < first; n++) c.queue.push(line({ kind: 'craft', n }))
      c.queue.push(...endLines(end).map(line))
      c.last = Math.max(c.last, end.number, ...end.numbers)
    }
    if (!now || now <= c.last) return
    if (!c.last) c.queue.push(line({ kind: 'note', text: `connected, now at #${now}` }))
    else {
      const from = Math.max(c.last + 1, now - SHOW + 1)
      if (from > c.last + 1) c.queue.push(line({ kind: 'note', text: `${from - c.last - 1} more` }))
      for (let n = from; n <= now; n++) c.queue.push(line({ kind: 'craft', n }))
    }
    c.last = now
  }, [now, end])
  useEffect(() => {
    if (!idle) return
    let i = 0
    const say = () => { const c = s.current; c.queue.push({ id: ++c.id, kind: 'note', text: IDLE[i++ % IDLE.length] }) }
    say()
    const timer = setInterval(say, IDLE_MS)
    return () => clearInterval(timer)
  }, [idle])
  useEffect(() => {
    const timer = setInterval(() => {
      const q = s.current.queue
      if (!q.length) return
      const next = q.splice(0, Math.ceil(q.length / 10)).map(l => ({ ...l, at: l.at || Date.now() }))
      setLines(old => [...old, ...next].slice(-SHOW))
    }, STEP_MS)
    return () => clearInterval(timer)
  }, [])
  return lines
}

/** «12/min»: насколько занята коллекция. */
export function speedOf(rate) {
  if (!(rate > 0)) return null
  if (rate >= 1) return `${rate.toFixed(rate < 10 ? 1 : 0)}/sec`
  const min = rate * 60
  return min >= 1 ? `${Math.round(min)}/min` : `${Math.max(1, Math.round(min * 60))}/hour`
}
