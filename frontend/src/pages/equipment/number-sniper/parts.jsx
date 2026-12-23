import { useState } from 'react'

// Мелочи, общие для экранов Number Sniper
export const Padlock = ({ size = 24 }) => (
  <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
    <rect x="5" y="10.5" width="14" height="10" rx="2.5" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
  </svg>
)

export const Practice = () => <p className="ns-practice">Practice · nothing is spent</p>

/** Картинка подарка из списка адресов: номер могли сжечь, тогда берём следующий. */
export function GiftImg({ src, ...rest }) {
  const [i, setI] = useState(0)
  return <img src={src[Math.min(i, src.length - 1)]} alt="" decoding="async" onError={() => setI(k => Math.min(k + 1, src.length - 1))} {...rest} />
}
