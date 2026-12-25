// Анимации карточки лота (04.12.2026: вынесено из ListingCard.jsx без изменений):
//   fate     — лот пропал (сгорел/продан/снят/уехал): играем анимацию из fate.js, потом onFateDone;
//   _price   — цена сменилась: «хил»/«удар» и перелистывание цифр (priceFx.js);
//   isBest   — стала Best Price, пока на экране: пробегает блик;
//   entering — добралась снизу после пропажи другой: «въезд»;
//   item._drop — новый лот любого маркета: падает сверху «трёхтонным блоком» (fate.playDrop, этап 3).
// Возвращает ref на саму карточку и на цену (туда кладётся слой перелистывания цифр).
import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import { FATE_ANIM, enter, playDrop } from './fate'
import { playPriceFx, rollDigits, shine } from './priceFx'

export function useCardFx({ item, isBest, fate, entering, onFateDone }) {
  const hostRef = useRef(null)
  const priceRef = useRef(null)

  const fateRef = useRef(null)
  // свежий onFateDone без перезапуска анимации, если родитель передал новую функцию
  const onFateDoneRef = useRef(onFateDone)
  useEffect(() => { onFateDoneRef.current = onFateDone })
  useEffect(() => {
    const host = hostRef.current
    if (!fate || !host || fateRef.current) return
    fateRef.current = fate
    // доиграла — список убирает карточку, остальные подъезжают (CollectionListings → flip)
    ;(FATE_ANIM[fate] || FATE_ANIM.gone)(host)
      .catch(() => {})
      .then(() => onFateDoneRef.current?.(item.nft_address))
  }, [fate, item.nft_address])

  // цена сменилась (item._price от CollectionListings): «хил» или «удар» — один раз на каждую смену
  const priceKey = item._price?.key
  const priceDir = item._price?.dir
  const priceFrom = item._price?.from
  useEffect(() => {
    if (!priceKey) return
    playPriceFx(hostRef.current, priceDir).catch(() => {})
    rollDigits(priceRef.current, Number(priceFrom).toFixed(2), Number(priceKey).toFixed(2), priceDir)
  }, [priceKey, priceDir, priceFrom])

  // стала Best Price, пока на экране (не при первой отрисовке) — пробегает блик
  const wasBest = useRef(isBest)
  useEffect(() => {
    if (isBest && !wasBest.current) shine(hostRef.current)
    wasBest.current = isBest
  }, [isBest])

  // въезд снизу играем один раз — по значению entering в момент появления карточки
  const [enterOnMount] = useState(entering)
  useEffect(() => { if (enterOnMount && hostRef.current) enter(hostRef.current) }, [enterOnMount])

  // новый лот: падение играем один раз, при появлении — до первой отрисовки (иначе на миг видно
  // карточку на месте, а потом она «улетает» вверх и падает)
  const [dropOnMount] = useState(!!item._drop)
  useLayoutEffect(() => { if (dropOnMount && hostRef.current) playDrop(hostRef.current).catch(() => {}) }, [dropOnMount])

  return { hostRef, priceRef }
}
