import { useEffect, useState } from 'react'
import { canWatch, listWatches, prepareWatchSearch, setWatchActive } from '../../../api/watches'
import { EyeGlyph } from '../../equipment/Eye'
import { TOOLS } from '../../equipment/tools'
import Dec from './Dec'

// Твои оверватчи в Portfolio (11.12.2026, решение пользователя: «тот же список, что в Equipment,
// в стиле Portfolio, над оружейной»). Глаз — пауза / включить; тап по строке — открыть поиск
// слежки в Search; «OPEN ›» — Equipment. Слежек нет — подсказка, где их поставить.

const toolOf = w => TOOLS.find(t => t.id === (w.tool || 'sniper')) || TOOLS[0]

function line(w) {
  const p = w.params || {}
  if (w.tool === 'model') return `${p.under ?? 8}% under model floor`
  if (w.tool === 'black') return `${w.backdrops.join(', ')} · ≤ floor +${p.over ?? 20}%`
  if (w.tool === 'rares') return p.crafted ? 'crafted · near floor' : `rarity ≤ ${p.rarity_max ?? 1}% · near floor`
  if (w.tool === 'numbers') return `special numbers · ≤ ${p.max_price} TON`
  if (w.tool === 'dip') return `floor −${p.drop ?? 10}%`
  if (w.tool === 'arb') return `+${p.gap ?? 8}% after fees`
  const what = [w.models.length ? (w.models.length > 2 ? `${w.models.length} models` : w.models.join(', ')) : 'any model',
    w.backdrops.length ? w.backdrops.join(', ') : null].filter(Boolean).join(' · ')
  const cond = w.mode === 'price' ? `≤ ${w.price} TON` : w.mode === 'cheaper' && w.price ? `under ${w.price} TON` : 'new lots'
  return `${what} · ${cond}`
}

export default function Overwatches({ onOpenEquipment, onOpenSearch }) {
  const [items, setItems] = useState(null)
  const allowed = canWatch()

  useEffect(() => {
    if (!allowed) return
    let alive = true
    listWatches().then(r => alive && setItems(r.items)).catch(() => alive && setItems([]))
    return () => { alive = false }
  }, [allowed])

  if (!allowed || items === null) return null
  const live = items.filter(w => w.active && !w.blocked).length

  async function toggle(w) {
    setItems(prev => prev.map(x => x.id === w.id ? { ...x, active: !w.active } : x))
    try {
      await setWatchActive(w.id, !w.active)
    } catch {
      setItems(prev => prev.map(x => x.id === w.id ? { ...x, active: w.active } : x))
    }
  }

  return (
    <>
      <div className="hq-sh">
        <Dec className="hq-lb" text="OVERWATCHES" delay={1400} />
        <button className="hq-go" onClick={onOpenEquipment}><Dec text={items.length ? `${live} LIVE · OPEN ›` : 'OPEN ›'} delay={1450} /></button>
      </div>
      {items.length === 0 ? (
        <button className="hqo-empty" onClick={onOpenEquipment}>
          No overwatches yet — set one up in Equipment ›
        </button>
      ) : (
        <div className="hqo-list">
          {items.map(w => {
            const tool = toolOf(w)
            return (
              <div key={w.id} className={`hqo${w.active ? ' on' : ''}`} style={{ '--c': tool.color }}>
                <button className="hqo-main" onClick={() => {
                  prepareWatchSearch(w.tool === 'sniper' || !w.tool ? w : { ...w, models: [], backdrops: w.tool === 'black' ? w.backdrops : [] })
                  onOpenSearch()
                }}>
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke={tool.color} strokeWidth="2"
                    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={tool.icon} /></svg>
                  <span className="hqo-t">
                    <b>{w.collection.toUpperCase()}{w.tool && w.tool !== 'sniper' ? ` · ${tool.name.toUpperCase()}` : ''}</b>
                    <small>{line(w)}</small>
                  </span>
                </button>
                <button className="hqo-eye" onClick={() => toggle(w)} aria-pressed={w.active}
                  aria-label={`${w.active ? 'Pause' : 'Resume'} ${w.collection}`}>
                  <EyeGlyph on={w.active} />
                </button>
              </div>
            )
          })}
        </div>
      )}
    </>
  )
}
