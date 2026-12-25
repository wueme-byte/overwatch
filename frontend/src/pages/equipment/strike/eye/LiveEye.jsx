import { useEffect, useImperativeHandle, useRef } from 'react'
import { isAppActive } from '../../../../lib/appActive'
import { SHOWCASE } from '../orders'
import { createEye, drawMini } from './scene'
import { loadShape } from './shapes'

const BIG = { w: 393, h: 400, cy: 182.6, eye: 163, gift: 136 }
const SMALL = { w: 132, h: 136, cy: 53.4, eye: 49, gift: 40, small: true }
const FRAME = [24, 45]                      // мс между кадрами: на экране ~30 в секунду, на кнопке ~20 — бережём батарею
const SLOW = 18                             // мс на кадр — телефону тяжело, рисуем менее резко

/** collections — что ищет человек (пусто — глаз поглядывает и изредка показывает SHOWCASE); off — глаз спит; won — коллекция только что купленного; still — нас сейчас не видно.
    onForm(collection | null, got). ref: show(collection | null) — превратиться сейчас. */
export default function LiveEye({ collections, off = false, won = null, still = false, small = false, onForm, ref }) {
  const canvas = useRef(null), eye = useRef(null), shown = useRef([]), told = useRef(onForm), stop = useRef(still), late = useRef(null)
  useEffect(() => { told.current = onForm; stop.current = still })
  useImperativeHandle(ref, () => ({ show: c => eye.current?.want(c ? Math.max(0, shown.current.indexOf(c) + 1) : 0) }), [])

  useEffect(() => {
    const cv = canvas.current, box = small ? SMALL : BIG
    const e = eye.current = createEye(cv, { ...box, onForm: (i, got) => told.current?.(i ? shown.current[i - 1] : null, got) })
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let sharp = small ? 3 : 2, last = 0, n = 0, spent = 0, id = 0, width = cv.clientWidth, seen = true, alive = true
    const scale = () => Math.max(.5, width / box.w * Math.min(devicePixelRatio || 1, sharp))
    const paint = ms => { if (width) e.draw(ms / 1000, scale()) }
    const frame = ms => {
      id = requestAnimationFrame(frame)
      if (stop.current || !seen || !isAppActive() || ms - last < FRAME[+small]) return
      last = ms
      const t = performance.now()
      paint(ms)
      spent += performance.now() - t
      if (++n === 30) { if (spent / n > SLOW && sharp > 1.5) sharp -= .5; n = spent = 0 }
    }
    const resized = new ResizeObserver(() => { width = cv.clientWidth; if (calm) paint(1000) })
    const visible = new IntersectionObserver(([x]) => { seen = x.isIntersecting })
    resized.observe(cv)
    visible.observe(cv)
    late.current = calm ? () => paint(1000) : null           // без движения: один кадр, глаз открыт
    const look = p => {
      const r = cv.getBoundingClientRect(), c = v => Math.max(-1, Math.min(1, v))
      e.look(c((p.clientX - r.left - r.width / 2) / (r.width * .45)), c((r.top + r.height * .45 - p.clientY) / (r.height * .45)), performance.now() / 1000)
    }
    document.fonts?.load("700 10px 'JetBrains Mono'").catch(() => {}).then(() => {
      if (!alive) return
      if (calm) paint(1000)
      else id = requestAnimationFrame(frame)
    })
    if (!small) { addEventListener('pointermove', look, { passive: true }); addEventListener('pointerdown', look, { passive: true }) }
    return () => {
      alive = false
      cancelAnimationFrame(id)
      resized.disconnect()
      visible.disconnect()
      removeEventListener('pointermove', look)
      removeEventListener('pointerdown', look)
    }
  }, [small])

  const idle = !collections.length, key = (idle ? SHOWCASE : collections).join('|')
  useEffect(() => {
    let alive = true
    const list = key.split('|')
    Promise.all(list.map(loadShape)).then(all => {
      if (!alive) return
      const have = list.map((c, i) => [c, all[i]]).filter(([, s]) => s)
      shown.current = have.map(([c]) => c)
      eye.current.set({ shapes: have.map(([, s]) => s), idle, won: won ? shown.current.indexOf(won) + 1 : 0 })
      late.current?.()
    })
    return () => { alive = false }
  }, [key, idle, won])
  useEffect(() => { eye.current.set({ off }); late.current?.() }, [off])

  return <canvas ref={canvas} aria-hidden="true" />
}

export function MiniGift({ collection }) {
  const ref = useRef(null)
  useEffect(() => {
    let alive = true
    loadShape(collection).then(s => { if (alive && s) drawMini(ref.current, s, Math.min(3, devicePixelRatio || 1)) })
    return () => { alive = false }
  }, [collection])
  return <canvas ref={ref} className="stk-mini" width="44" height="44" aria-hidden="true" />
}
