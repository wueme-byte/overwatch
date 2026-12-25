// Чем красив номер — подпись в Number Sniper; обычный номер — null
export function luckOf(n) {
  const s = String(n)
  if (n < 10) return 'Single digit'
  if (/^(.)\1+$/.test(s)) return 'Same digits'
  if (n % 1000 === 0 || (n < 10000 && n % 100 === 0)) return 'Round'
  if (s.length > 2 && ('0123456789'.includes(s) || '9876543210'.includes(s))) return 'In a row'
  if (s.length > 2 && s === [...s].reverse().join('')) return 'Mirror'
  return s.includes('777') ? 'Lucky 777' : null
}
