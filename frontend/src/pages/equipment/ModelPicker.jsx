import { useEffect, useMemo, useState } from 'react'
import { fetchListings } from '../../api/listings'
import { useRarity } from '../../hooks/useRarity'
import { useModelSprite } from '../../hooks/useModelSprite'
import { makeModelIcons } from '../../lib/modelIcons'
import ModelRadar from '../search/components/collection/ModelRadar'

// Поле «Models» в настройках Under model (13.12.2026): тот же круг моделей, что в Search.
// Список моделей с числом лотов — тот же ответ, что при открытии коллекции в Search
// (уже загруженная коллекция — мгновенно). Ничего не выбрано — инструмент следит за всеми.
// text — надписи на языке настройки (21.12: RU/UK в ToolConfig); без него — английский
const EN = {
  allModels: 'All models', models: n => `${n} models`, pickFirst: 'Pick a collection first',
  modelsFailed: 'Couldn’t load models — retry', modelsLoading: 'Loading models…',
}

export default function ModelPicker({ collection, value, onChange, color, text = EN }) {
  const [data, setData] = useState({ collection: null, models: [], item: null, failed: false })
  const [open, setOpen] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchListings({ collection, page: 1, pageSize: 1 })
      .then(r => alive && setData({ collection, models: r.models || [], item: r.items?.[0] || null, failed: false }))
      .catch(() => alive && setData({ collection, models: [], item: null, failed: true }))
    return () => { alive = false }
  }, [collection, attempt])

  const mine = data.collection === collection
  const models = useMemo(() => (mine ? data.models : []), [mine, data.models])
  const rarity = useRarity(collection || '', models)
  // 21.12 (Strike: «долго грузит, а открываешь — пусто»): круг открываем, как только есть хоть
  // какой-то список моделей — из лотов ИЛИ из редкости (она приходит быстрее у новой коллекции).
  // Пусто и загрузка не удалась — «Retry», а не пустой круг.
  const ready = models.length > 0 || Object.keys(rarity).length > 0
  const failed = mine && data.failed && !ready
  const sprite = useModelSprite(collection || '')
  const giftBase = (data.item?.name || '').split(' #')[0]
  const icons = useMemo(() => makeModelIcons(data.item?.collection_address, giftBase, sprite),
    [data.item?.collection_address, giftBase, sprite])

  const label = () => {
    if (!collection) return text.pickFirst
    if (failed) return text.modelsFailed
    if (!ready) return text.modelsLoading
    if (!value.length) return `${text.allModels} ›`
    return `${value.length <= 2 ? value.join(', ') : text.models(value.length)} ›`
  }
  return (
    <>
      <button className="eq-chip" disabled={!collection || (!ready && !failed)}
        onClick={() => (failed ? setAttempt(a => a + 1) : setOpen(true))}
        style={{ alignSelf: 'flex-start', ...(value.length ? { background: `${color}29`, borderColor: `${color}99`, color: '#fff' } : {}) }}>
        {label()}
      </button>
      {open && (
        <ModelRadar title={collection} models={models} rarity={rarity} selected={value} icons={icons} pick
          onApply={picked => { onChange(picked); setOpen(false) }} onClose={() => setOpen(false)} />
      )}
    </>
  )
}
