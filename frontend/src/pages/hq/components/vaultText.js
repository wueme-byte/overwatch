// Короткие надписи экрана Vault

/** Адрес кошелька: «UQAf…c3Gx». */
export function short(a) {
  return a && a.length > 10 ? `${a.slice(0, 4)}…${a.slice(-4)}` : a || ''
}

/** Время записи: «24.12 18:05». */
export function when(ts) {
  const d = new Date(ts * 1000)
  const p = n => String(n).padStart(2, '0')
  return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`
}
