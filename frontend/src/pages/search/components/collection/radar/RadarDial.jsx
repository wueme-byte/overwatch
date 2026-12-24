import ModelIcon from '../../ModelIcon'
import { BOX } from '../../../../../lib/radarLayout'
import { PURPLE, tierColor } from './look'

const PRESS_SCALE = 1.9
const ICON_GAP = 1        // маска почти во всю свою ячейку (у картинок и так прозрачные края)

// Круг радара: секторы, луч, подписи по краю и маски. box — размер на экране; нажатия — useRadarPress
export default function RadarDial({ box, L, grp, labels, crafted, icons, picked, available, press }) {
  const { pressed, focus, handlers } = press
  return (
    <div
      {...handlers}
      style={{
        position: 'absolute', left: 0, top: 0, width: BOX, height: BOX,
        transform: `scale(${box / BOX})`, transformOrigin: '0 0',
        touchAction: 'none', cursor: 'crosshair', WebkitTapHighlightColor: 'transparent', userSelect: 'none',
      }}
    >
      <div style={{ position: 'absolute', inset: 0, borderRadius: '50%', pointerEvents: 'none',
        background: 'radial-gradient(circle, rgba(23,18,42,0) 0 19px, rgba(23,18,42,0.92) 20px 193px, rgba(23,18,42,0) 194px)',
        boxShadow: '0 0 0 1px rgba(139,92,246,0.25), 0 0 60px rgba(124,58,237,0.25)' }} />
      {grp.groups.length > 1 && L.spans.map(([a0], i) => {
        const from = L.hubR ? L.hubR + 2 : 21
        return <div key={i} style={{ position: 'absolute', left: BOX / 2, top: BOX / 2, width: 1.5, height: 193 - from,
          background: 'rgba(167,139,250,0.22)', transformOrigin: '0 0', transform: `rotate(${a0 + 180}deg) translateY(${from}px)`, pointerEvents: 'none' }} />
      })}
      <div className="ow-radar-sweep" style={{ position: 'absolute', inset: 3, borderRadius: '50%', pointerEvents: 'none',
        background: 'conic-gradient(from 0deg, rgba(255,255,255,0.10), rgba(255,255,255,0) 50deg, rgba(255,255,255,0) 360deg)',
        animation: 'ow-radar-sweep 6s linear infinite', animationPlayState: pressed !== null ? 'paused' : 'running' }} />

      {grp.hub.length > 0 && (
        <div style={{ position: 'absolute', left: BOX / 2 - L.hubR, top: BOX / 2 - L.hubR, width: L.hubR * 2, height: L.hubR * 2,
          boxSizing: 'border-box', borderRadius: '50%', pointerEvents: 'none',
          border: '1.5px solid rgba(167,139,250,0.55)',
          // непрозрачный (11.12): здесь самые редкие модели, список под радаром не должен просвечивать
          background: 'radial-gradient(circle, #402c71, #17122a 75%)',
          boxShadow: '0 0 16px rgba(139,92,246,0.35)' }} />
      )}

      {labels.map(l => (
        <span key={l.label} style={{ position: 'absolute', left: l.x, top: l.y, transform: `translate(-50%, -50%) rotate(${l.rot}deg)`,
          fontSize: 10.5, fontWeight: 800, whiteSpace: 'nowrap', pointerEvents: 'none',
          color: crafted ? tierColor(l.label) : 'rgba(196,181,253,0.8)' }}>{l.label}</span>
      ))}

      {L.points.map(p => {
        const on = picked.has(p.name)
        const dim = focus !== null && p.g !== focus
        const big = pressed === p.name
        const layer = on ? 2 : 1
        const shown = available(p.name) ? 1 : 0.35
        return (
          <span
            key={p.name}
            className="ow-radar-dot"
            style={{
              position: 'absolute', left: p.x - L.size / 2, top: p.y - L.size / 2, width: L.size, height: L.size,
              borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none',
              transform: `scale(${big ? p.base * PRESS_SCALE : p.base})`, zIndex: big ? 30 : layer,
              opacity: dim ? 0.15 : shown,
              background: on ? 'rgba(139,92,246,0.45)' : 'transparent',
              boxShadow: on ? `0 0 0 1.5px ${PURPLE}, 0 0 12px rgba(139,92,246,0.9)` : 'none',
            }}
          >
            <ModelIcon name={p.name} size={L.size - ICON_GAP} icons={icons} />
          </span>
        )
      })}

      {!grp.hub.length && (
        <div style={{ position: 'absolute', left: BOX / 2 - 18, top: BOX / 2 - 18, width: 36, height: 36, borderRadius: '50%',
          background: '#8b5cf6', boxShadow: '0 0 18px rgba(139,92,246,0.9)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 14, fontWeight: 800, pointerEvents: 'none' }}>{picked.size}</div>
      )}
    </div>
  )
}
