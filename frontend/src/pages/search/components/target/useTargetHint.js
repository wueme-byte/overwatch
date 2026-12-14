import { useState } from 'react'
import { loadPref, savePref } from '../../../../lib/cloudPrefs'

// Когда показывать подсказку TARGET (14.12.2026, решение владельца — оба случая):
//   * пришёл из Equipment ради TARGET (intro) — всегда;
//   * просто открывает коллекции — один раз, начиная с SHOW_FROM-го открытия (первые разы экран
//     и так новый). Закрыл подсказку или уже взял цель — больше не показываем.
// Экран коллекции создаётся заново для каждой коллекции (key), поэтому решаем один раз при создании.
const DONE = 'ow:hint:target'
const OPENS = 'ow:hint:target:n'
const SHOW_FROM = 3

export function useTargetHint({ enabled, intro }) {
  const [show, setShow] = useState(() => {
    if (!enabled) return false
    const n = (Number(loadPref(OPENS, 0)) || 0) + 1
    savePref(OPENS, n)
    return intro || (!loadPref(DONE, false) && n >= SHOW_FROM)
  })
  return { show, close: () => { savePref(DONE, true); setShow(false) } }
}
