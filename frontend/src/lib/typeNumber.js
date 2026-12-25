/** Клавиши набора: к числу value дописали цифры keys. Больше max не набрать — остаётся прежнее. fresh — начинаем заново. */
export function typeNumber(value, keys, max, fresh = false) {
  const next = +`${fresh || !value ? '' : value}${keys}`
  return next > max ? value : next
}
export const dropDigit = value => Math.floor(value / 10)
