import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { BOX } from '../../../../../lib/radarLayout'
import { SHORT_SCREEN } from './look'

// Место под круг: areaRef — на блок, где он живёт; box — его размер; short — невысокий экран
export function useRadarSize() {
  // размер круга — сколько помещается между шапкой и низом (на маленьких экранах меньше)
  const areaRef = useRef(null)
  const [box, setBox] = useState(BOX)
  const [short, setShort] = useState(() => window.innerHeight < SHORT_SCREEN)
  useEffect(() => {
    const onResize = () => setShort(window.innerHeight < SHORT_SCREEN)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  useLayoutEffect(() => {
    const el = areaRef.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect()
      setBox(Math.max(220, Math.min(r.width - 4, r.height - 4, 440)))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  return { areaRef, box, short }
}
