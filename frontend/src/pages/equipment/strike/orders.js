// Заявки Bot Buy: какие работают прямо сейчас (общее для кнопки в Equipment и самого экрана)
export const isDone = s => s.bought >= s.qty
export const isEnded = (s, now) => !!s.expires && s.expires * 1000 < now
export const isWorking = (s, now) => s.active && !isDone(s) && !isEnded(s, now)

const LOOKS = 6                            // во столько подарков глаз превращается по кругу
/** Коллекции работающих заявок без повторов, новые первыми. */
export const wanted = (strikes, now) => [...new Set([...strikes].reverse().filter(s => isWorking(s, now)).map(s => s.collection))].slice(0, LOOKS)

// нечего искать: глаз поглядывает и изредка показывает что-нибудь красивое (просьба владельца 26.12.2026)
export const SHOWCASE = ['Electric Skulls', 'Heroic Helmets']

const FRESH = 600                          // с — столько куплённое ещё новость
const plain = s => s.toLowerCase().replace(/[^a-z0-9]/g, '')
/** Последняя настоящая покупка, если она свежая: { collection, gift, price }. Лот «Myth Mask #7» → заявка на «Myth Masks». */
export function justBought(data, now) {
  const shot = data.shots?.find(h => h.result === 'bought')
  if (!shot?.done_at || now / 1000 - shot.done_at > FRESH) return null
  const name = plain(shot.gift.split('#')[0])
  const order = data.strikes.find(s => plain(s.collection).startsWith(name.slice(0, -1)))
  return order ? { collection: order.collection, gift: shot.gift, price: shot.price } : null
}
