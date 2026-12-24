import { useEffect, useRef } from 'react'
import { backStack } from '../lib/backStack'

/** Как закрыть то, что сейчас открыто, — для кнопки «Назад» Telegram (lib/backStack.js).
 *  level — SCREEN | INNER | SHEET | POPUP; on: false — сейчас закрывать нечего. */
export default function useBackButton(close, level, on = true) {
  const ref = useRef(close)
  useEffect(() => { ref.current = close })
  useEffect(() => (on ? backStack.add(() => ref.current?.(), level) : undefined), [level, on])
}
