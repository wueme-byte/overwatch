import { useEffect, useState } from 'react'
import { fetchRarity, modelImageUrl } from '../../api/listings'

// Что поймает Rares в выбранной коллекции (12.12.2026, решение пользователя): две самые редкие
// категории по проценту Telegram — их находит сервер сам (watch_match.LotIndex.rarest), здесь
// только показываем: две плашки «0.5% · 2 модели» с картинкой модели (21.12, макет «Инструменты:
// проще» — был круг с секторами, новичку непонятный). Значение поля — true, когда есть что ловить
// (кнопка запуска доступна). text — надписи на языке настройки.

const pct = s => (String(s).trim().endsWith('%') ? parseFloat(String(s).replace(',', '.')) : NaN)

// две самые редкие категории — с процентами по точному значению
function rareTiers(rarity) {
  // 13.12: «редкие» — только реже 3 %, как на сервере (watch_match.RARE_MAX_PCT)
  const values = [...new Set(Object.values(rarity).map(pct).filter(v => Number.isFinite(v) && v < 3))].sort((a, b) => a - b)
  const names = v => Object.keys(rarity).filter(n => pct(rarity[n]) === v)
  const [first, second] = values
  return {
    first: first === undefined ? null : { label: `${first}%`, names: names(first) },
    second: second === undefined ? null : { label: `${second}%`, names: names(second) },
  }
}

const EN = {
  rarePick: 'Pick a collection — we find its rarest models.', rareLoading: 'Loading the models…', rareFailed: 'Couldn’t load this collection’s models.',
  retry: 'Try again', rareNone: 'No models rarer than 3% in this collection.', rareAuto: 'We pick them for you — nothing to set',
  modelCount: n => `${n} model${n === 1 ? '' : 's'}`,
}

export default function RarePreview({ collection, onChange, color, text = EN }) {
  const [loaded, setLoaded] = useState({ collection: null, rarity: null, failed: false })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchRarity(collection).then(r => {
      if (!alive) return
      const clean = Object.fromEntries(Object.entries(r).filter(([k]) => !k.startsWith('__')))
      setLoaded({ collection, rarity: clean, failed: false })
      onChange(!!rareTiers(clean).first)
    }).catch(() => {
      if (!alive) return
      setLoaded({ collection, rarity: null, failed: true })
      onChange(false)
    })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- onChange новый на каждый рендер
  }, [collection, attempt])

  if (!collection) return <div className="eq-rr-empty" style={{ '--c': color }}><span>{text.rarePick}</span></div>
  const mine = loaded.collection === collection
  if (mine && loaded.failed) {
    return (
      <div className="eq-rr-empty" style={{ '--c': color }}>
        <span>{text.rareFailed}</span>
        <button className="eq-chip" onClick={() => { onChange(false); setAttempt(a => a + 1) }}>{text.retry}</button>
      </div>
    )
  }
  if (!mine) return <div className="eq-rr-empty" style={{ '--c': color }}><span>{text.rareLoading}</span></div>

  const { first, second } = rareTiers(loaded.rarity)
  if (!first) return <div className="eq-rr-empty" style={{ '--c': color }}><span>{text.rareNone}</span></div>

  return (
    <div className="eq-rr" style={{ '--c': color }}>
      <div className="eq-rr-tiers">
        {[first, second].filter(Boolean).map(tier => (
          <span key={tier.label} className="eq-rr-tier">
            <img src={modelImageUrl(collection, tier.names[0])} alt="" width="36" height="36" loading="lazy"
              onError={e => { e.currentTarget.style.visibility = 'hidden' }} />
            <span><b>{tier.label}</b><small>{text.modelCount(tier.names.length)}</small></span>
          </span>
        ))}
      </div>
      <small className="eq-rr-sum">{text.rareAuto}</small>
    </div>
  )
}
