export const num = n => Number(n).toLocaleString('en-US')

/** «about 12 min» по расстоянию до номера и скорости (номеров в секунду); скорости нет — null. */
export function eta(gap, rate) {
  if (!(rate > 0) || gap <= 0) return null
  const min = gap / rate / 60
  if (min < 1) return 'less than a minute'
  if (min < 90) return `about ${Math.round(min)} min`
  if (min < 48 * 60) return `about ${Math.round(min / 60)} h`
  return `about ${Math.round(min / 1440)} days`
}
