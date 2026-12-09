import { fmtTon, fmtUsd } from '../fmt'

/* Сводка по инвентарю (лист «More info») — по разделам, только то, что честно считается из
   настоящих данных: подарки и их цены (hq.py), редкость от Telegram, история флора (series),
   курс TON. Строка, для которой данных нет, просто не показывается. */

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

export default function Intel({ data }) {
  const gifts = data.gifts
  if (!gifts.length) return null
  const total = data.total_ton, usd = data.ton_usd
  const priced = gifts.filter(g => g.floor_ton)
  const byCol = new Map(), perCol = new Map()
  for (const g of gifts) {
    const c = g.collection || g.title
    byCol.set(c, (byCol.get(c) || 0) + (g.floor_ton || 0))
    perCol.set(c, (perCol.get(c) || 0) + 1)
  }
  const cols = [...byCol.entries()].sort((a, b) => b[1] - a[1])
  const topCol = cols[0]
  const top3 = cols.slice(0, 3).reduce((a, c) => a + c[1], 0)
  const top = gifts[0]                                   // сервер отдаёт дорогие первыми
  const cheap = priced[priced.length - 1]
  const name = g => `${g.title} #${g.number}`

  // Black: сколько штук, какая доля стоимости, сколько добавляет против той же модели на обычном фоне
  const black = gifts.filter(g => g.backdrop === 'Black')
  const blackVal = black.reduce((a, g) => a + (g.floor_ton || 0), 0)
  const premium = black.filter(g => g.price_by === 'black' && g.model_floor)
    .reduce((a, g) => a + (g.floor_ton - g.model_floor), 0)

  // редкость: модель с наименьшей долей (Telegram, промилле), самый низкий номер
  const rare = gifts.filter(g => g.model_rarity > 0).sort((a, b) => a.model_rarity - b.model_rarity)[0]
  const low = [...gifts].sort((a, b) => a.number - b.number)[0]

  const moves = weekMoves(data.series, [...byCol.keys()])
  const best = moves[0], worst = moves[moves.length - 1]
  const ch = data.change
  const chUsd = ch && usd ? (total - total / (1 + ch.pct / 100)) * usd : null

  return (
    <>
      <Section title="INVENTORY" rows={[
        ['NFT', `${gifts.length}`],
        ['COLLECTIONS', `${byCol.size}`],
        data.regular > 0 && ['REGULAR', `${data.regular}`, 'not upgraded · no market price'],
        priced.length > 1 && ['AVG PER NFT', `${fmtTon(total / priced.length)} TON`, usd ? `≈ ${fmtUsd(total / priced.length * usd)}` : null],
      ]} />
      <Section title="VALUE" rows={[
        ['TOP GIFT', name(top), top.floor_ton ? `${fmtTon(top.floor_ton)} TON · ${top.backdrop || ''}` : null],
        cheap && cheap !== top && ['CHEAPEST', name(cheap), `${fmtTon(cheap.floor_ton)} TON · ${cheap.backdrop || ''}`],
        // в топ-коллекции один подарок — строка повторила бы TOP GIFT
        byCol.size > 1 && perCol.get(topCol[0]) > 1 && ['TOP COLLECTION', topCol[0], total ? `${fmtTon(topCol[1])} TON · ${(topCol[1] / total * 100).toFixed(1)}%` : null],
        byCol.size > 3 && total > 0 && ['TOP 3 COLLECTIONS', `${(top3 / total * 100).toFixed(0)}% of value`, cols.slice(0, 3).map(c => c[0]).join(' · ')],
        premium > 0 && ['BLACK PREMIUM', `+${fmtTon(premium)} TON`, 'over the same models on regular backdrops'],
      ]} />
      <Section title="RARITY" rows={[
        black.length > 0 && ['BLACK', `${black.length} of ${gifts.length}`, total ? `${(blackVal / total * 100).toFixed(0)}% of value` : null],
        rare && ['RAREST MODEL', `${rare.model}`, `${permille(rare.model_rarity)} of ${rare.title} gifts`],
        low && ['LOWEST NUMBER', name(low)],
      ]} />
      <Section title="MARKET · 7D" rows={[
        chUsd != null && ['INVENTORY', `${chUsd >= 0 ? '+' : '−'}${fmtUsd(Math.abs(chUsd))}`, pct(ch.pct), ch.pct >= 0 ? 'up' : 'dn'],
        best && ['BEST', best[0], pct(best[1]), best[1] >= 0 ? 'up' : 'dn'],
        // «худшая» — только если правда упала; всё растёт — «слабее всех»
        worst && moves.length > 1 && [worst[1] < 0 ? 'WORST' : 'WEAKEST', worst[0], pct(worst[1]), worst[1] >= 0 ? 'up' : 'dn'],
        usd && ['GRAM RATE', `$${usd.toFixed(3)}`, 'CoinGecko'],
      ]} />
      {priced.length < gifts.length && <Section title="NOTE" rows={[['NO PRICE', `${gifts.length - priced.length}`, 'not on sale anywhere']]} />}
    </>
  )
}
