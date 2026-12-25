// Чем кончился выстрел Number Sniper: какой наш номер ближе всех к цели и как об этом сказать
const NEAR = 3

/** Цель, если поймали; иначе ближайший к ней наш номер; наших нет — null. */
export function closest(target, mine) {
  return mine?.length ? mine.reduce((a, b) => (Math.abs(b - target) < Math.abs(a - target) ? b : a)) : null
}

/** «Почти» — только когда наш номер и вправду рядом. */
export function missText(target, mine) {
  const best = closest(target, mine)
  if (best === null) return 'Someone was faster this time.'
  const off = Math.abs(best - target)
  return off <= NEAR ? `You got #${best}, just ${off} away.` : `Missed. Your closest was #${best}.`
}
