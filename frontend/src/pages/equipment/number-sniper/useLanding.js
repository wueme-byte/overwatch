import { useEffect, useState } from 'react'
import { feel } from './feel'

export const FLY_MS = 780, HOLD_MS = 1800     // летит; глаз держит цвет итога

/** Где сейчас номер got: 'fly' летит, 'land' попал в глаз, 'rest' — итог показали, глаз снова смотрит на счётчик. */
export function useLanding(got) {
  const [at, setAt] = useState({ got: null, phase: '' })
  useEffect(() => {
    if (!got) return
    const land = setTimeout(() => { setAt({ got, phase: 'land' }); feel.end(got.hit) }, FLY_MS)
    const rest = setTimeout(() => setAt({ got, phase: 'rest' }), FLY_MS + HOLD_MS)
    return () => { clearTimeout(land); clearTimeout(rest) }
  }, [got])
  if (!got) return ''
  return at.got === got ? at.phase : 'fly'
}
