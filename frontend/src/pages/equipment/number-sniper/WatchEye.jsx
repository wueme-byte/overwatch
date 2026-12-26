import './watchEye.css'

/* Глаз Overwatch — логотип, врезанный в стальной щиток с болтами (25.12.2026, выбор владельца «Железо»): та же
   потёртая машина, что клавиатура (Keypad.jsx). Номера идут за стеклом зрачка, там, где в логотипе подарок. Контур века — путь до цели.
   Выстрел (shot) — моргание. tone: won — весь зелёный, lost — тёмно-оранжевый (свет ложится на щиток), shut — закрыт,
   busy — ищет взглядом. burst — поймали: от век расходятся волны, из радужки летят лучи. Двигаются только transform и opacity, рисунок не перерисовывается. */
const LID = 'M20 133C74 62 124 32 180 32S286 62 340 133C286 204 236 234 180 234S74 204 20 133Z'
const FIBRES = Array.from({ length: 72 }, (_, i) => {          // лучи радужки: тонкие, разной длины
  const a = i * 5 * Math.PI / 180, from = 112 + (i * 29) % 26, to = from + 14 + (i * 47) % 44
  const at = r => `${(180 + r * Math.cos(a)).toFixed(1)} ${(133 + r * Math.sin(a)).toFixed(1)}`
  return `M${at(from)}L${at(to)}`
})
const AROUND = [2, 1, 0, -1, -2]                     // какие номера в зрачке: сверху будущие, снизу прошедшие

function Numbers({ now, target, mine, fast }) {
  return (
    <div className={`we-tape${fast ? ' fast' : ''}`} aria-hidden="true">
      {AROUND.map(d => now + d).filter(n => n > 0 || (n === 0 && !now)).map(n => {
        const own = n <= now && mine?.includes(n)     // чей номер, видно только когда он вышел
        const cls = n && n === target ? (own ? ' own' : mine && n <= now ? ' taken' : ' goal') : own ? ' mine' : ''
        return <span key={n} className={`we-n${cls}`} style={{ '--d': now - n }}><b>{n || '#0'}</b></span>
      })}
    </div>
  )
}

// > 77 < : на какой номер смотреть; > #0 < — ещё никто не улучшил (now не задан — счётчик не прочитан). Стоят на месте у краёв зрачка, номера едут между ними
const Marks = () => (
  <svg className="we-marks" viewBox="0 0 100 100" fill="none" aria-hidden="true"><path d="M4 44l5 6-5 6M96 44l-5 6 5 6" /></svg>
)

export default function WatchEye({ now, target, mine, fast, shot = 0, tone = '', arc = 0, tense, burst, big, size = 'full', label }) {
  const digits = String(big ?? Math.max(now || 0, target || 0)).length
  return (
    <div className={`we we-${size} ${tone}${tense ? ' tense' : ''}${target ? ' aim' : ''}`} role={label ? 'img' : undefined} aria-label={label} style={{ '--digits': Math.max(3, digits) }}>
      <div className="we-plate" />
      <div className="we-ball">
        <div className="we-iris"><i className="we-rays" /><i className="we-tint" /></div>
        <div className="we-pupil">
          {big === undefined && now != null && now >= 0 && <><Numbers now={now} target={target} mine={mine} fast={fast} /><Marks /></>}
          {big !== undefined && <b className="we-big">{big}</b>}
        </div>
        <i className="we-glint" />
        <div className={`we-lids${shot ? ' shot' : ''}`} key={shot}><i /><i /></div>
      </div>
      <svg className="we-line" viewBox="0 0 360 266" fill="none" aria-hidden="true">
        <path className="we-slot" d={LID} />
        <path className="we-rim" d={LID} />
        {arc > 0 && ['we-arc halo', 'we-arc'].map(c => <path key={c} className={c} d={LID} pathLength="100" strokeDasharray="100" style={{ strokeDashoffset: 100 - Math.min(100, arc) }} />)}
      </svg>
      {burst && (
        <svg className="we-burst" viewBox="0 0 360 266" fill="none" aria-hidden="true">
          <g className="we-fibres">{FIBRES.map((d, i) => <path key={i} d={d} stroke={i % 3 ? '#4dff9a' : '#d6ffe8'} />)}</g>
          <path d={LID} stroke="#4dff9a" /><path d={LID} stroke="#1fc873" /><path d={LID} stroke="#4dff9a" />
        </svg>
      )}
    </div>
  )
}
