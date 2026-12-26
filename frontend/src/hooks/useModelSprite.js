import { useState, useEffect } from 'react'
import { fetchModelSprite } from '../api/listings'

// Общая картинка моделей коллекции (одна вместо десятков иконок; см. sprites.py на сервере).
// Первый раз сервер собирает её несколько секунд — переспрашиваем каждые 4 с, до минуты.
// Отдаём её только когда сама картинка уже скачалась: до этого иконки грузятся по одной,
// как раньше, поэтому список не ждёт картинку. Новая коллекция = новый экран (key в Search).
export function useModelSprite(collectionName) {
  const [sprite, setSprite] = useState(null)

  useEffect(() => {
    if (!collectionName) return         // коллекцию ещё не выбрали (настройки инструмента)
    let alive = true, tries = 0, timer
    const again = () => { if (alive && ++tries < 15) timer = setTimeout(load, 4000) }
    const load = () => fetchModelSprite(collectionName)
      .then(info => {
        if (!alive) return
        if (!info?.ready) return again()
        const img = new Image()
        img.onload = () => alive && setSprite({ ...info, missing: new Set(info.missing || []) })
        img.src = info.url
      })
      .catch(again)
    load()
    return () => { alive = false; clearTimeout(timer) }
  }, [collectionName])

  return sprite
}
