import { useEffect, useRef, useState } from 'react'
import { getFilters, saveFilters, setLast } from '../../../api/savedSearch'

// Выбранные модели и цвета экрана коллекции
export function useFilters(col, view) {
  // мультивыбор: массивы выбранных моделей/цветов; пустой массив = «все»
  // выбор помнится между запусками (api/savedSearch.js)
  // view — временный просмотр по ссылке из сообщения (14.12): свои фильтры, сохранённый поиск не трогаем,
  // пока человек сам их не поменяет
  const [modelFilter, setModelFilter]       = useState(() => (view ? view.models : getFilters(col.name).models))
  const [backdropFilter, setBackdropFilter] = useState(() => (view ? view.backdrops : getFilters(col.name).backdrops))
  const viewKey = useRef(view ? JSON.stringify([view.models, view.backdrops]) : null)

  useEffect(() => { if (!viewKey.current) setLast(col.name) }, [col.name])
  useEffect(() => {
    if (viewKey.current === JSON.stringify([modelFilter, backdropFilter])) return   // просмотр по ссылке — не сохраняем
    viewKey.current = null                                                             // человек поменял сам — дальше как обычно
    saveFilters(col.name, modelFilter, backdropFilter)
  }, [col.name, modelFilter, backdropFilter])

  return { modelFilter, setModelFilter, backdropFilter, setBackdropFilter }
}
