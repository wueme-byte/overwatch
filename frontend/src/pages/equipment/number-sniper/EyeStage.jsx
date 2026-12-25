import { useLayoutEffect, useRef } from 'react'
import { FLY_MS } from './useLanding'
import WatchEye from './WatchEye'

/* Глаз и номер, который в него прилетает (25.12.2026, идея владельца). После выстрела наш номер вылезает из своей
   строки терминала, вырастает и попадает в зрачок: поймали — глаз загорается зелёным, промах — тёмно-оранжевым.
   Терминал всё это время работает дальше. got: { id, n, hit }, phase — из useLanding, from — ref терминала. */
const GHOSTS = [0, 45, 90]                           // мс — сам номер и два следа за ним

function Flyer({ n, from }) {
  const box = useRef(null)
  useLayoutEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const line = from.current?.querySelector(`[data-n="${n}"]`) || from.current
    const a = line?.getBoundingClientRect(), b = box.current.getBoundingClientRect()
    if (!a) return
    const x = a.left + Math.min(a.width, 60) / 2 - b.left - b.width / 2, y = a.top + a.height / 2 - b.top - b.height / 2
    const runs = [...box.current.children].map((el, i) => el.animate([
      { transform: `translate(${x}px, ${y}px) scale(.24)`, color: '#4dff9a', easing: 'cubic-bezier(.2,.7,.3,1)' },
      { transform: `translate(${x * 0.12}px, ${y * 0.5}px) scale(1.85)`, color: '#ffffff', offset: 0.52, easing: 'cubic-bezier(.6,0,.9,.6)' },
      { transform: 'none', color: '#ffffff' },
    ], { duration: FLY_MS - GHOSTS[i], delay: GHOSTS[i], fill: 'both' }))
    return () => runs.forEach(r => r.cancel())
  }, [n, from])
  return <div className="we-fly" ref={box} style={{ '--digits': Math.max(3, String(n).length) }} aria-hidden="true">{GHOSTS.map(g => <b key={g}>{n}</b>)}</div>
}

export default function EyeStage({ got, phase, from, size = 'full', ...eye }) {
  const landed = phase === 'land'
  const look = landed ? { big: got.n, tone: got.hit ? 'won' : 'lost', burst: got.hit } : phase === 'fly' ? { ...eye, big: '' } : eye
  return (
    <div className={`we-stage ${size}`}>
      <WatchEye {...look} size={size} label={eye.label} />
      {phase === 'fly' && <Flyer key={got.id} n={got.n} from={from} />}
    </div>
  )
}
