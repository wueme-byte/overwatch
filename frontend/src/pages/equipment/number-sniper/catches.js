import { loadPref, savePref } from '../../../lib/cloudPrefs'

// Пойманное (25.12.2026). Охоты хранит сервер (number_sniper/hunts.py, caught), пристрелку — облако Telegram:
// пары [номер, секунды], новые первыми.
const KEY = 'ow:ns:caught', KEEP = 100
export const RANGE_GIFT = { title: 'Vice Cream', slug: 'ViceCream' }

const saved = () => { const v = loadPref(KEY, []); return Array.isArray(v) ? v.filter(x => Array.isArray(x) && x[0] > 0) : [] }

export function keepCatch(number) {
  savePref(KEY, [[number, Math.round(Date.now() / 1000)], ...saved().filter(([n]) => n !== number)].slice(0, KEEP))
}

/** Всё пойманное, новое первым: { key, title, slug, number, ended }. */
export function allCatches(hunts = []) {
  const range = saved().map(([number, ended]) => ({ key: `r${number}`, ...RANGE_GIFT, number, ended }))
  return [...hunts.map(h => ({ key: `h${h.id}`, ...h })), ...range].sort((a, b) => b.ended - a.ended)
}
