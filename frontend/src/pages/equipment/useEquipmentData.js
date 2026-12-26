import { useEffect, useState } from 'react'
import { canWatch } from '../../api/watches'
import { known, load, loadSoon, remember } from './preload'

/* Что экран Equipment знает от сервера: Bot Buy (strike), Number Sniper (numbers) и слежки.
   Показываем то, что успела загрузить главная (preload.js), и обновляем в фоне.
   strike и numbers: undefined — ещё грузится, null — закрыт человеку или не ответил. */
export default function useEquipmentData() {
  const [strike, setStrike] = useState(() => known('strike'))
  const [numbers, setNumbers] = useState(() => known('numbers'))
  // слежки с сервера (12.12): и «Your overwatches», и какие инструменты горят (Model floor,
  // Black hunter, Sniper — если у человека есть включённая слежка этого инструмента)
  const [watchItems, setWatchItems] = useState(() => known('watches')?.items ?? null)
  const [watchMax, setWatchMax] = useState(() => known('watches')?.max || 5)      // мест для слежек: 5, у владельца 10 (сервер)
  const showWatches = r => { setWatchItems(r?.items || []); setWatchMax(r?.max || 5) }
  const loadStrike = () => load('strike').then(setStrike)
  const reloadWatches = () => load('watches').then(showWatches)
  useEffect(() => {
    loadSoon('strike').then(setStrike)
    loadSoon('numbers').then(setNumbers)
    if (canWatch()) loadSoon('watches').then(showWatches)
  }, [])
  // правки на экране — тоже в запас: вернулись сюда, а удалённое не мелькает
  useEffect(() => remember('numbers', numbers), [numbers])
  useEffect(() => { if (watchItems) remember('watches', { items: watchItems, max: watchMax }) }, [watchItems, watchMax])

  return { strike, loadStrike, numbers, setNumbers, watchItems, setWatchItems, watchMax, reloadWatches }
}
