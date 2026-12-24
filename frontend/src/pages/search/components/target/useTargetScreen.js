import { useEffect, useMemo, useRef, useState } from 'react'
import { TARGET_ON } from '../../../equipment/tools'
import { cfgLangOf } from '../../../equipment/cfgText'
import { searchText } from '../../../equipment/searchText'
import { initialLang } from '../../../equipment/toolInfo'
import { askWriteAccess, canWatch, createWatch, listWatches } from '../../../../api/watches'
import { FAILED, notify } from '../../../../lib/notify'
import { useTargetHint } from './useTargetHint'
import { useTargetPress } from './useTargetPress'

// Всё про TARGET на экране коллекции: долгое нажатие, шторка, подсказка и показ «пальцем».
// pointer — обработчики живого списка (useLiveList): палец на экране нужен обоим.
export function useTargetScreen({ col, items, loading, scrollRef, pointer, targetIntro }) {
  // TARGET: долгое нажатие на карточку → прицел → шторка «что ловить» (components/target)
  const [targetItem, setTargetItem] = useState(null)
  const [maxWatches, setMaxWatches] = useState(5)                 // мест для слежек: 5, у владельца 10
  const [myWatches, setMyWatches] = useState([])                 // слежки человека: цели этой коллекции — в уголках
  const [fresh, setFresh] = useState(null)                       // только что захваченный подарок — вспышка
  useEffect(() => {
    if (!TARGET_ON || !canWatch()) return
    let alive = true
    listWatches().then(r => { if (alive) { setMyWatches(r.items); setMaxWatches(r.max || 5) } }).catch(() => {})
    return () => { alive = false }
  }, [])
  const targeted = useMemo(() => new Set(myWatches.filter(w => w.tool === 'target' && w.collection === col.name)
    .map(w => w.params?.name)), [myWatches, col.name])

  async function lockTarget(item, { events, under }) {
    const allowed = await askWriteAccess()             // как «Overwatch this search»: без разрешения бот не напишет
    try {
      const w = await createWatch({
        tool: 'target', collection: col.name,
        models: item.model ? [item.model] : [], backdrops: item.attributes?.Backdrop ? [item.attributes.Backdrop] : [],
        params: { name: item.name, addr: item.nft_address, events, under },
      })
      setMyWatches(prev => [...prev.filter(x => x.id !== w.id), w])
      setTargetItem(null)
      setFresh(item.name)
      setTimeout(() => setFresh(f => (f === item.name ? null : f)), 700)
      hint.close()
      if (!allowed) notify(searchText(cfgLangOf(initialLang())).muted)
    } catch (e) {
      if (e.status === 409) notify(searchText(cfgLangOf(initialLang())).full(maxWatches))
      else notify(e.status === 429 ? 'Too many new watches this hour — try again later' : FAILED)
    }
  }
  const { press, handlers: targetHandlers } = useTargetPress({
    enabled: TARGET_ON,
    onLock: addr => { const it = (items || []).find(x => x.nft_address === addr); if (it) setTargetItem(it) },
  })
  // подсказка «зажми лот» (14.12, решение владельца): пришёл из Equipment ради TARGET — всегда;
  // иначе один раз, с третьего открытия коллекции (TargetHint.useTargetHint)
  const hint = useTargetHint({ enabled: TARGET_ON, intro: targetIntro })
  // из Equipment — один раз «показываем пальцем» на первой обычной карточке: прицел сходится сам
  const [demoEl, setDemoEl] = useState(null)
  const demoDone = useRef(false)
  useEffect(() => {
    if (!TARGET_ON || !targetIntro || demoDone.current || !items?.length || loading) return
    demoDone.current = true
    const t1 = setTimeout(() => setDemoEl(scrollRef.current?.querySelectorAll('[data-addr]')[1] || null), 900)
    const t2 = setTimeout(() => setDemoEl(null), 900 + 1400)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [targetIntro, items, loading, scrollRef])

  useEffect(() => {
    const el = press?.el
    if (!el) return
    el.classList.add('tg-pressing')
    return () => el.classList.remove('tg-pressing')
  }, [press])
  const handlers = {
    ...targetHandlers,
    onPointerDown: e => { pointer.onPointerDown(e); targetHandlers.onPointerDown(e) },
    onPointerUp: e => { pointer.onPointerUp(e); targetHandlers.onPointerUp(e) },
    onPointerCancel: e => { pointer.onPointerCancel(e); targetHandlers.onPointerCancel(e) },
    onScroll: e => { pointer.onScroll(e); targetHandlers.onScroll(e) },
  }

  return {
    handlers, hint, targetItem, setTargetItem, lockTarget, maxWatches, count: myWatches.length,
    reticle: press?.el || demoEl,
    markOf: name => {
      if (!targeted.has(name)) return null
      return fresh === name ? 'fresh' : 'on'
    },
  }
}
