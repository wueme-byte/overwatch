import { useEffect, useState } from 'react'
import { fetchListings } from '../../../api/listings'

const NONE = { col: null, model: null, fits: null, best: null }

// Цены вокруг правила: флор коллекции и выбранных моделей, сколько лотов подходит прямо сейчас
// и почём самый дешёвый на каждом маркете (best — из Search);
// заодно — фоны коллекции. maxOf(флор коллекции) — текущая верхняя цена правила в GRAM
export function useStrikeFloors({ collection, models, backdrops, maxOf }) {
  const [allBackdrops, setAllBackdrops] = useState([])
  const [floors, setFloors] = useState(NONE)
  const maxTon = maxOf(floors.col)

  // фоны коллекции и флор коллекции
  useEffect(() => {
    if (!collection) return
    let alive = true
    fetchListings({ collection, page: 1, pageSize: 1 }).then(r => {
      if (!alive) return
      setAllBackdrops(r.backdrops || [])
      setFloors(f => ({ ...f, col: r.items?.[0] ? Number(r.items[0].price_ton) : null }))
    }).catch(() => {})
    return () => { alive = false }
  }, [collection])

  // флор выбранных моделей и «сколько лотов подходит прямо сейчас»
  useEffect(() => {
    if (!collection) return
    let alive = true
    const t = setTimeout(() => {
      const q = models.length ? fetchListings({ collection, model: models, page: 1, pageSize: 1 }) : Promise.resolve(null)
      q.then(r => alive && setFloors(f => ({ ...f, model: r?.items?.[0] ? Number(r.items[0].price_ton) : null }))).catch(() => {})
      if (maxTon > 0) {
        fetchListings({ collection, model: models, backdrop: backdrops, maxTon, page: 1, pageSize: 1 })
          .then(r => alive && setFloors(f => ({ ...f, fits: r.total, best: r.best || {} }))).catch(() => {})
      } else setFloors(f => ({ ...f, fits: null, best: null }))
    }, 350)
    return () => { alive = false; clearTimeout(t) }
  }, [collection, models, backdrops, maxTon])

  return { floors, allBackdrops, maxTon, reset: () => setFloors(NONE) }
}
