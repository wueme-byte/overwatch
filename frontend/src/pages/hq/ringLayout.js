import { fmtUsd } from './fmt'

// Куски кольца штаба (AssetRing) — чистый расчёт без React, поэтому с тестами
// (ringLayout.test.js; аудит, шаг 8). Что и почему — в шапке AssetRing.jsx.
export const REGULAR = '__regular'   // ключ серого куска «неулучшенные»
export const MIN_ARC = 32            // px: минимальный кусок — помещается картинка ~27px
export const TRUE_SHARE = 0.25       // эта доля кольца всегда делится строго по настоящим долям

// mode 'value' | 'count'; C — длина окружности в px.
// → { sg: [{key, s, v, col, len, label}], minL } в порядке slices (+ серый в конце).
// Каждый ненулевой кусок получает minL, остаток кольца — по настоящим долям.
export function ringSegments({ slices, regular, colors, mode, tonUsd, C }) {
  const sg = slices.map(s => ({ key: s.key, s, v: mode === 'count' ? s.count : s.value, col: colors.get(s.key) }))
  if (regular) sg.push({ key: REGULAR, s: null, v: mode === 'count' ? regular : 0, col: 'rgba(255,255,255,.3)' })
  const units = sg.reduce((a, s) => a + s.v, 0) || 1
  const active = sg.filter(s => s.v > 0).length || 1
  const minL = Math.min(MIN_ARC, C * (1 - TRUE_SHARE) / active)
  const spare = C - minL * active
  for (const s of sg) {
    s.len = s.v > 0 ? minL + spare * s.v / units : 0
    const usd = s.s && mode === 'value' && tonUsd ? fmtUsd(s.s.value * tonUsd) : null
    s.label = usd || `×${s.s ? s.s.count : regular}`
  }
  return { sg, minL }
}
