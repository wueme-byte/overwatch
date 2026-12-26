import LiveEye from './strike/eye/LiveEye'
import { isWaiting, wanted } from './strike/orders'

// Кнопка BOT BUY в ряду .eq-row (26.12.2026, выбор владельца): живой глаз из символов прямо в фоне Equipment, без своей
// плашки. Есть работающие заявки — превращается в подарки, которые ищет; нет — просто поглядывает по сторонам (закрыт, только если покупки остановлены у всех). Bot Buy в коде — прежний Strike.
// Стили — в equipment.css, НЕ в strike.css: тот грузится только вместе с экраном.
export default function StrikeEntry({ data, open, onOpen }) {
  const n = data.armed
  const waiting = data.strikes.filter(s => isWaiting(s, data))
  return (
    <button className={`eq-q eq-q-buy${n ? ' live' : ''}`} onClick={onOpen}>
      <span className="eq-live"><LiveEye small collections={wanted(data.strikes.filter(s => !waiting.includes(s)), data.at)} off={data.paused} still={open} /></span>
      <b>BOT BUY</b>
      <small>{n ? `${n} working` : waiting.length ? 'Top up to start' : 'Buys for you'}</small>
    </button>
  )
}
