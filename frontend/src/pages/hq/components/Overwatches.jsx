import { useEffect, useState } from 'react'
import { canWatch, listWatches, prepareWatchSearch } from '../../../api/watches'
import WatchRow from '../../equipment/WatchRow'
import Dec from './Dec'

// Твои оверватчи в Portfolio (11.12.2026, решение пользователя: «тот же список, что в Equipment,
// в стиле Portfolio, над оружейной»). Глаз только показывает: открыт — следит, закрыт — пауза
// (13.12: настраивают слежки только в Equipment); тап по строке — открыть поиск слежки в Search;
// «OPEN ›» — Equipment. Слежек нет — подсказка, где их поставить.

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
          {items.map(w => (
            <WatchRow key={w.id} w={w} readOnly onOpen={() => {
              prepareWatchSearch(w.tool === 'sniper' || !w.tool ? w : { ...w, models: [], backdrops: w.tool === 'black' ? w.backdrops : [] })
              onOpenSearch()
            }} />
          ))}
        </div>
      )}
    </>
  )
}
