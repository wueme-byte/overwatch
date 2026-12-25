import { fmtTon, fmtUsd } from '../fmt'

/* Сводка по инвентарю (лист «More info») — по разделам, только то, что честно считается из
   настоящих данных: подарки и их цены (hq.py), редкость от Telegram, история флора (series),
   курс GRAM. Строка, для которой данных нет, просто не показывается. */

const pct = v => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(1)}%`
const permille = p => `${(p / 10).toFixed(p < 10 ? 2 : 1)}%`   // промилле Telegram → проценты

// изменение флора коллекции за неделю по её линии (series): [[коллекция, %], ...] от лучшей
function weekMoves(series, names) {
  const out = []
  for (const n of names) {
    const pts = series?.[n]
    if (!pts || pts.length < 2) continue
    const end = pts[pts.length - 1][0]
    const week = pts.filter(p => p[0] >= end - 7 * 86400)
    if (week.length < 2) continue
    out.push([n, (week[week.length - 1][1] - week[0][1]) / week[0][1] * 100])
  }
  return out.sort((a, b) => b[1] - a[1])
}

function Section({ title, rows }) {
  const list = rows.filter(Boolean)
  if (!list.length) return null
  return (
    <div className="hqi">
      <div className="hqi-h"><span className="hq-lb">{title}</span></div>
      {list.map(([k, v, sub, tone]) => (
        <div key={k} className="hqi-row">
          <span className="hq-lb">{k}</span>
          <span className="hqi-v"><b>{v}</b>{sub && <small className={tone || ''}>{sub}</small>}</span>
        </div>
      ))}
    </div>
  )
}

const nameOf = g => `${g.title} #${g.number}`
const share = (part, total, digits = 0) => (total ? `${(part / total * 100).toFixed(digits)}%` : null)
const tone = v => (v >= 0 ? 'up' : 'dn')

function inventoryRows(data, priced, colCount) {
  const { total_ton: total, ton_usd: usd } = data
  return [
    ['NFT', `${data.gifts.length}`],
    ['COLLECTIONS', `${colCount}`],
    data.regular > 0 && ['REGULAR', `${data.regular}`, 'not upgraded · no market price'],
    priced.length > 1 && ['AVG PER NFT', `${fmtTon(total / priced.length)} GRAM`, usd ? `≈ ${fmtUsd(total / priced.length * usd)}` : null],
  ]
}

function valueRows({ gifts, total_ton: total }, priced, cols) {
  const top = gifts[0]                                   // сервер отдаёт дорогие первыми
  const cheap = priced[priced.length - 1]
  const topCol = cols[0], first3 = cols.slice(0, 3)
  const top3 = first3.reduce((a, c) => a + c.value, 0)
  // сколько Black добавляет против той же модели на обычном фоне
  const premium = gifts.filter(g => g.backdrop === 'Black' && g.price_by === 'black' && g.model_floor)
    .reduce((a, g) => a + (g.floor_ton - g.model_floor), 0)
  return [
    ['TOP GIFT', nameOf(top), top.floor_ton ? `${fmtTon(top.floor_ton)} GRAM · ${top.backdrop || ''}` : null],
    cheap && cheap !== top && ['CHEAPEST', nameOf(cheap), `${fmtTon(cheap.floor_ton)} GRAM · ${cheap.backdrop || ''}`],
    // в топ-коллекции один подарок — строка повторила бы TOP GIFT
    cols.length > 1 && topCol.count > 1 && ['TOP COLLECTION', topCol.name, total ? `${fmtTon(topCol.value)} GRAM · ${share(topCol.value, total, 1)}` : null],
    cols.length > 3 && total > 0 && ['TOP 3 COLLECTIONS', `${share(top3, total)} of value`, first3.map(c => c.name).join(' · ')],
    premium > 0 && ['BLACK PREMIUM', `+${fmtTon(premium)} GRAM`, 'over the same models on regular backdrops'],
  ]
}

function rarityRows({ gifts, total_ton: total }) {
  const black = gifts.filter(g => g.backdrop === 'Black')
  const blackVal = black.reduce((a, g) => a + (g.floor_ton || 0), 0)
  // модель с наименьшей долей (Telegram, промилле), самый низкий номер
  const rare = gifts.filter(g => g.model_rarity > 0).sort((a, b) => a.model_rarity - b.model_rarity)[0]
  const low = [...gifts].sort((a, b) => a.number - b.number)[0]
  return [
    black.length > 0 && ['BLACK', `${black.length} of ${gifts.length}`, total ? `${share(blackVal, total)} of value` : null],
    rare && ['RAREST MODEL', `${rare.model}`, `${permille(rare.model_rarity)} of ${rare.title} gifts`],
    low && ['LOWEST NUMBER', nameOf(low)],
  ]
}

function marketRows({ total_ton: total, ton_usd: usd, change: ch, series }, names) {
  const moves = weekMoves(series, names)
  const best = moves[0], worst = moves[moves.length - 1]
  const chUsd = ch && usd ? (total - total / (1 + ch.pct / 100)) * usd : null
  return [
    chUsd != null && ['INVENTORY', `${chUsd >= 0 ? '+' : '−'}${fmtUsd(Math.abs(chUsd))}`, pct(ch.pct), tone(ch.pct)],
    best && ['BEST', best[0], pct(best[1]), tone(best[1])],
    // «худшая» — только если правда упала; всё растёт — «слабее всех»
    worst && moves.length > 1 && [worst[1] < 0 ? 'WORST' : 'WEAKEST', worst[0], pct(worst[1]), tone(worst[1])],
    usd && ['GRAM RATE', `$${usd.toFixed(3)}`, 'CoinGecko'],
  ]
}

// коллекции инвентаря, дорогие первыми: { name, value — GRAM, count — подарков }
function collectionsOf(gifts) {
  const by = new Map()
  for (const g of gifts) {
    const name = g.collection || g.title
    const c = by.get(name) || { name, value: 0, count: 0 }
    by.set(name, { name, value: c.value + (g.floor_ton || 0), count: c.count + 1 })
  }
  return [...by.values()].sort((a, b) => b.value - a.value)
}

export default function Intel({ data }) {
  const gifts = data.gifts
  if (!gifts.length) return null
  const priced = gifts.filter(g => g.floor_ton)
  const cols = collectionsOf(gifts)
  return (
    <>
      <Section title="INVENTORY" rows={inventoryRows(data, priced, cols.length)} />
      <Section title="VALUE" rows={valueRows(data, priced, cols)} />
      <Section title="RARITY" rows={rarityRows(data)} />
      <Section title="MARKET · 7D" rows={marketRows(data, cols.map(c => c.name))} />
      {priced.length < gifts.length && <Section title="NOTE" rows={[['NO PRICE', `${gifts.length - priced.length}`, 'not on sale anywhere']]} />}
    </>
  )
}
