import { useState } from 'react'

// Мелочи, общие для экранов Number Sniper
export const Padlock = ({ size = 24 }) => (
  <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
    <rect x="5" y="10.5" width="14" height="10" rx="2.5" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
  </svg>
)

/** Картинка подарка из списка адресов: номер могли сжечь, тогда берём следующий. */
export function GiftImg({ src, ...rest }) {
  const [i, setI] = useState(0)
  if (i >= src.length) return <GiftSign {...rest} />
  return <img src={src[i]} alt="" decoding="async" onError={() => setI(k => k + 1)} {...rest} />
}

/** Подарок с логотипа — когда картинки нет ни одной. */
const GiftSign = ({ width = 64, height = 64 }) => (
  <svg className="ns-sign" aria-hidden="true" width={width} height={height} viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinejoin="round">
    <path d="M14 24h36v8H14zM17 32h30v18H17zM32 24v26M32 24c-14 0-13-12-6-11 4 .5 6 6 6 11zM32 24c14 0 13-12 6-11-4 .5-6 6-6 11z" />
  </svg>
)
