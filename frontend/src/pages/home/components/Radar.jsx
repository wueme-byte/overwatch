import { GiftIcon } from './HomeIcons'

// Радар над карточками главной: шкала, лучи, подарок в центре. Только transform/opacity
// (см. историю нагрева 07.12 в index.css); вынесен из index.jsx (аудит, шаг 14).

/* ── helpers ────────────────────────────────────────────── */
const polar = (cx, cy, r, deg) => {
  const a = (deg - 90) * Math.PI / 180
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
}

/* ── radar component ────────────────────────────────────── */
export default function Radar() {
  const C = 90, R = 86

  // tick marks every 30°
  const ticks = Array.from({ length: 12 }, (_, i) => {
    const deg = i * 30
    const isMajor = i % 3 === 0
    const [x1, y1] = polar(C, C, R - (isMajor ? 7 : 4), deg)
    const [x2, y2] = polar(C, C, R, deg)
    return { x1, y1, x2, y2, isMajor }
  })

  // blips
  const blips = [
    { cx: 130, cy: 48,  r: 2.8, dur: '2.8s', delay: '0s',    color: '#a78bfa' },
    { cx: 50,  cy: 118, r: 2.2, dur: '3.5s', delay: '0.7s',  color: '#c4b5fd' },
    { cx: 138, cy: 100, r: 2.0, dur: '4.1s', delay: '1.4s',  color: '#7c3aed' },
    { cx: 58,  cy: 42,  r: 1.8, dur: '3.2s', delay: '2.0s',  color: '#a78bfa' },
    { cx: 118, cy: 138, r: 1.6, dur: '4.6s', delay: '0.4s',  color: '#c4b5fd' },
  ]

  return (
    <div style={{
      position: 'relative', width: 180, height: 180, marginBottom: -20,
      WebkitMaskImage: 'radial-gradient(circle, black 44%, transparent 70%)',
      maskImage: 'radial-gradient(circle, black 44%, transparent 70%)',
    }}>
      <svg width="180" height="180" viewBox="0 0 180 180" style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <radialGradient id="radarBg" cx="50%" cy="50%" r="50%">
            <stop offset="0%"   stopColor="#1a0b35" stopOpacity="0.95"/>
            <stop offset="55%"  stopColor="#0e0720" stopOpacity="0.6"/>
            <stop offset="100%" stopColor="#080808" stopOpacity="0"/>
          </radialGradient>

          {/* sweep trail — conic из центра */}
          <radialGradient id="trailFade" cx="50%" cy="50%" r="50%">
            <stop offset="10%"  stopColor="#6d28d9" stopOpacity="0.0"/>
            <stop offset="100%" stopColor="#6d28d9" stopOpacity="0.35"/>
          </radialGradient>

        </defs>

        {/* bg */}
        <circle cx={C} cy={C} r={R} fill="url(#radarBg)"/>

        {/* outer dashed ring */}
        <circle cx={C} cy={C} r={R} fill="none"
          stroke="rgba(139,92,246,0.25)" strokeWidth="0.8"
          strokeDasharray="3 5"/>

        {/* inner rings */}
        {[62, 42, 22].map((r, i) => (
          <circle key={r} cx={C} cy={C} r={r} fill="none"
            stroke={`rgba(139,92,246,${0.07 + i * 0.02})`} strokeWidth="0.6"/>
        ))}

        {/* sector lines every 45° */}
        {[0,45,90,135].map(deg => {
          const [x2,y2] = polar(C,C,R,deg)
          const [x1,y1] = polar(C,C,0,deg)
          return <line key={deg} x1={x1} y1={y1} x2={x2} y2={y2}
            stroke="rgba(139,92,246,0.06)" strokeWidth="0.6"/>
        })}

        {/* tick marks */}
        {ticks.map((t,i) => (
          <line key={i} x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2}
            stroke={t.isMajor ? 'rgba(167,139,250,0.35)' : 'rgba(139,92,246,0.18)'}
            strokeWidth={t.isMajor ? 1 : 0.6}/>
        ))}

        {/* degree labels */}
        {['N','E','S','W'].map((lbl, i) => {
          const [x,y] = polar(C, C, R - 13, i * 90)
          return <text key={lbl} x={x} y={y+3.5} textAnchor="middle"
            fontSize="6" fill="rgba(167,139,250,0.35)" fontFamily="monospace" letterSpacing="0.5">
            {lbl}
          </text>
        })}

      </svg>

      {/* Движущиеся части радара — отдельными слоями HTML поверх неподвижного SVG.
          Их крутит и гасит видеокарта (только transform и opacity); раньше они жили
          внутри SVG, и весь радар перерисовывался 60 раз в секунду — телефон грелся (07.12.2026) */}
      {[0, 0.9, 1.8].map((delay, i) => (
        <div key={i} style={{
          position: 'absolute', left: C - R, top: C - R, width: R * 2, height: R * 2,
          borderRadius: '50%', boxSizing: 'border-box',
          border: `${1.2 - i * 0.3}px solid rgba(167,139,250,${0.7 - i * 0.2})`,
          transform: 'scale(0)', animation: `radarPulse 2.8s ${delay}s linear infinite`,
        }}/>
      ))}

      {/* луч со шлейфом — один слой, вращается целиком */}
      <div style={{ position: 'absolute', inset: 0, animation: 'sweep 3s linear infinite' }}>
        <svg width="180" height="180" viewBox="0 0 180 180" style={{ display: 'block' }}>
          <path d={`M${C},${C} L${C},${C-R} A${R},${R} 0 0,0 ${C-R},${C} Z`}
            fill="rgba(109,40,217,0.12)"/>
          <path d={`M${C},${C} L${C},${C-R} A${R},${R} 0 0,0 ${C - R*0.71},${C - R*0.71} Z`}
            fill="rgba(139,92,246,0.18)"/>
          <line x1={C} y1={C} x2={C} y2={C-R+2}
            stroke="rgba(192,168,255,0.9)" strokeWidth="1"/>
          <circle cx={C} cy={C-R+5} r="2.5" fill="#c4b5fd"/>
          <circle cx={C} cy={C-42} r="1.2" fill="rgba(167,139,250,0.6)"/>
        </svg>
      </div>

      {/* отметки целей: точка мигает, от неё расходится кольцо */}
      {blips.map((b, i) => (
        <div key={i}>
          <div style={{
            position: 'absolute', left: b.cx - b.r, top: b.cy - b.r, width: b.r * 2, height: b.r * 2,
            borderRadius: '50%', background: b.color,
            animation: `blipBlink ${b.dur} ${b.delay} ease-in-out infinite`,
          }}/>
          <div style={{
            position: 'absolute', left: b.cx - b.r * 4, top: b.cy - b.r * 4, width: b.r * 8, height: b.r * 8,
            borderRadius: '50%', boxSizing: 'border-box', border: `0.6px solid ${b.color}`,
            transform: 'scale(0)', animation: `blipRing ${b.dur} ${b.delay} ease-out infinite`,
          }}/>
        </div>
      ))}

      {/* core glow — поверх луча и отметок, как было */}
      <div style={{ position: 'absolute', left: C - 10, top: C - 10, width: 20, height: 20, borderRadius: '50%', background: 'rgba(109,40,217,0.3)' }}/>

      {/* center logo */}
      <div style={{
        position: 'absolute', top: '50%', left: '50%',
        transform: 'translate(-50%, -50%)',
        width: 36, height: 36, borderRadius: '50%',
        background: 'rgba(88,28,220,0.25)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: '#ddd6fe',
      }}>
        <GiftIcon/>
      </div>
    </div>
  )
}
