import ModelIcon from '../../ModelIcon'
import { PURPLE, tierColor, tint } from './look'

// Низ радара: подписи групп, лоток выбранных моделей и галочки чёрных фонов

// c — цвет уровня крафтовых (у обычных null), on — группа подсвечена
function groupColors(c, on) {
  if (c) return { color: c, background: tint(c, on ? 0.3 : 0.1), border: `1px solid ${tint(c, on ? 1 : 0.4)}` }
  return {
    color: PURPLE,
    background: on ? 'rgba(139,92,246,0.3)' : 'rgba(255,255,255,0.05)',
    border: `1px solid ${on ? '#a78bfa' : 'rgba(255,255,255,0.1)'}`,
  }
}

// группы: тап — подсветить только эту. У крафтовых кнопка в цвете своего уровня; числа моделей
// не пишем (сколько выбрано — в лотке ниже)
export function RadarLegend({ legend, focus, setFocus, crafted, short }) {
  return (
    <div className="ow-legend" style={{ flexShrink: 0, marginBottom: short ? 6 : 10, ...(short
      ? { overflowX: 'auto', scrollbarWidth: 'none', margin: '0 -16px 6px', padding: '0 16px' }
      : {}) }}>
    <div style={{ display: 'flex', gap: 6, justifyContent: 'center', flexWrap: short ? 'nowrap' : 'wrap', width: short ? 'max-content' : 'auto', margin: '0 auto' }}>
      {legend.map(g => {
        const on = focus === g.g
        const c = crafted ? tierColor(g.label) : null
        return (
          <button key={g.label + g.g} onClick={() => setFocus(on ? null : g.g)} aria-pressed={on} style={{
            padding: short ? '5px 10px' : '6px 11px', borderRadius: 999, cursor: 'pointer', fontSize: short ? 11 : 11.5, fontWeight: 700,
            flexShrink: 0, whiteSpace: 'nowrap',
            ...groupColors(c, on),
          }}>{g.label}</button>
        )
      })}
    </div>
    </div>
  )
}

export function PickedTray({ names: pickedList, icons, onClear, short, children }) {
  return (
    <div style={{ flexShrink: 0, display: 'flex', gap: 8 }}>
    <div style={{ flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: 10, padding: short ? '3px 12px' : '6px 12px', minHeight: short ? 36 : 46, boxSizing: 'border-box',
      borderRadius: 16, background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)' }}>
      <div style={{ flex: 1, minWidth: 0, display: 'flex', overflow: 'hidden' }}>
        {pickedList.slice(0, 12).map(n => (
          <span key={n} style={{ marginRight: -4 }}><ModelIcon name={n} size={short ? 26 : 30} icons={icons} /></span>
        ))}
      </div>
      <span style={{ fontSize: 13, fontWeight: 800, color: PURPLE, whiteSpace: 'nowrap' }}>{pickedList.length} selected</span>
      <button onClick={() => onClear()} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.55)', fontSize: 12, fontWeight: 600, padding: '8px 2px', cursor: 'pointer' }}>
        Clear
      </button>
    </div>
      {children}
    </div>
  )
}

// галочки чёрных фонов: одна узкая плашка в стиле соседней, в ней строчка на фон
export function BlackChecks({ blacks, picked: blackPick, toggle: toggleBlack, short }) {
  return (
    <div style={{
      flex: 'none', display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '3px 4px',
      minHeight: short ? 36 : 46, boxSizing: 'border-box', borderRadius: 16,
      background: 'rgba(23,18,42,0.9)', border: '1px solid rgba(139,92,246,0.25)',
    }}>
      {blacks.map(name => {
        const on = blackPick.has(name)
        return (
          <button key={name} onClick={() => toggleBlack(name)} aria-pressed={on} aria-label={`${name} backdrop`} style={{
            flex: 1, display: 'flex', alignItems: 'center', gap: 7, padding: '0 8px', border: 0, background: 'none',
            cursor: 'pointer', fontFamily: 'inherit', WebkitTapHighlightColor: 'transparent',
          }}>
            <i aria-hidden="true" style={{
              width: 14, height: 14, flex: 'none', borderRadius: '50%', boxSizing: 'border-box',
              display: 'flex', alignItems: 'center', justifyContent: 'center', transition: 'background .15s, border-color .15s',
              border: `1.25px solid ${on ? PURPLE : 'rgba(255,255,255,0.32)'}`, background: on ? PURPLE : 'transparent',
            }}>
              {on && <svg width="8" height="8" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>}
            </i>
            <span style={{
              fontSize: 11.5, fontWeight: 600, whiteSpace: 'nowrap', transition: 'color .15s',
              color: on ? '#fff' : 'rgba(255,255,255,0.55)',
            }}>{name}</span>
          </button>
        )
      })}
    </div>
  )
}
