import { useEffect, useState } from 'react'
import { strikeList } from '../../api/strike'
import { numberSniperMe } from '../../api/numberSniper'
import { canWatch, listWatches } from '../../api/watches'
import { isWorking } from './strike/orders'

/* Что экран Equipment знает от сервера: Bot Buy (strike), Number Sniper (numbers) и слежки. */
export default function useEquipmentData() {
  // Strike — только тем, кому открыт Vault (сервер отвечает 403 остальным): null — не знаем/закрыт
  const [strike, setStrike] = useState(null)
  const loadStrike = () => strikeList().then(d => {
    const now = Date.now()
    setStrike({ ...d, at: now, armed: d.strikes.filter(x => isWorking(x, now)).length })
  })
  useEffect(() => { loadStrike().catch(() => setStrike(null)) }, [])
  // Number Sniper (23.12): null — закрыт для этого человека или Telegram не ответил, плашки нет
  const [numbers, setNumbers] = useState(null)
  useEffect(() => { numberSniperMe().then(setNumbers).catch(() => setNumbers(null)) }, [])
  // слежки с сервера (12.12): и «Your overwatches», и какие инструменты горят (Model floor,
  // Black hunter, Sniper — если у человека есть включённая слежка этого инструмента)
  const [watchItems, setWatchItems] = useState(null)
  const [watchMax, setWatchMax] = useState(5)              // мест для слежек: 5, у владельца 10 (сервер)
  const reloadWatches = () => listWatches().then(r => { setWatchItems(r.items); setWatchMax(r.max || 5) }).catch(() => setWatchItems(w => w || []))
  useEffect(() => { if (canWatch()) reloadWatches() }, [])

  return { strike, loadStrike, numbers, setNumbers, watchItems, setWatchItems, watchMax, reloadWatches }
}
