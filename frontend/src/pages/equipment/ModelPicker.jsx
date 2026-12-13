import { useEffect, useMemo, useState } from 'react'
import { fetchListings } from '../../api/listings'
import { useRarity } from '../../hooks/useRarity'
import { useModelSprite } from '../../hooks/useModelSprite'
import { makeModelIcons } from '../../lib/modelIcons'
import ModelRadar from '../search/components/collection/ModelRadar'

// Поле «Models» в настройках Under model (13.12.2026): тот же круг моделей, что в Search.
// Список моделей с числом лотов — тот же ответ, что при открытии коллекции в Search
// (уже загруженная коллекция — мгновенно). Ничего не выбрано — инструмент следит за всеми.
export default function ModelPicker({ collection, value, onChange, color }) {
  const [data, setData] = useState({ collection: null, models: [], item: null })
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchListings({ collection, page: 1, pageSize: 1 })
      .then(r => alive && setData({ collection, models: r.models || [], item: r.items?.[0] || null }))
      .catch(() => alive && setData({ collection, models: [], item: null }))
    return () => { alive = false }
  }, [collection])

  const mine = data.collection === collection
  const models = useMemo(() => (mine ? data.models : []), [mine, data.models])
  const rarity = useRarity(collection || '', models)
  const sprite = useModelSprite(collection || '')
  const giftBase = (data.item?.name || '').split(' #')[0]
  const icons = useMemo(() => makeModelIcons(data.item?.collection_address, giftBase, sprite),
    [data.item?.collection_address, giftBase, sprite])

  const label = !value.length ? 'All models'
    : value.length <= 2 ? value.join(', ') : `${value.length} models`
  return (
    <>
      <button className="eq-chip" disabled={!collection || !mine} onClick={() => setOpen(true)}
        style={{ alignSelf: 'flex-start', ...(value.length ? { background: `${color}29`, borderColor: `${color}99`, color: '#fff' } : {}) }}>
        {!collection ? 'Pick a collection first' : !mine ? 'Loading models…' : `${label} ›`}
      </button>
      {open && (
        <ModelRadar title={collection} models={models} rarity={rarity} selected={value} icons={icons} pick
          onApply={picked => { onChange(picked); setOpen(false) }} onClose={() => setOpen(false)} />
      )}
    </>
  )
}
