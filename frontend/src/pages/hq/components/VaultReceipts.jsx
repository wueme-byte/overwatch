import { gram } from '../../../api/vault'
import { when } from './vaultText'

/* Vault: последние записи — бумажные чеки. */

// заголовок чека: пополнение, вывод, покупка Autobuy (ещё не куплено или не вышло — AUTOBUY)
const TITLE = { deposit: 'TOP UP', withdraw: 'WITHDRAW', buy: 'BOUGHT' }

function title(h) {
  if (h.kind === 'buy' && h.status !== 'done') return 'AUTOBUY'
  return TITLE[h.kind] || h.kind
}

// чем закончилось: «returned» — деньги вернулись; пополнение и готовое — ничего не пишем
function stateText(h) {
  if (h.status === 'failed') return ' · returned'
  if (h.kind === 'deposit' || h.status === 'done') return ''
  if (h.status === 'confirm') return ' · press Yes in the bot chat'
  return h.kind === 'buy' ? ' · buying…' : ' · sending…'
}

function tone(h) {
  if (h.status === 'failed') return 'void'
  return h.kind === 'deposit' ? 'plus' : ''
}

function Receipt({ h }) {
  const dep = h.kind === 'deposit', buy = h.kind === 'buy', tx = h.meta?.tx
  return (
    <div className="hqv-rec">
      <span>
        <b>{title(h)}</b>
        <small>
          #{h.id} · {when(h.created)}
          {buy && h.meta?.gift && ` · ${h.meta.gift}`}
          {!dep && ` · ${buy ? 'delivery' : 'fee'} ${gram(h.meta?.fee || 0)}`}
          {tx && ` · tx ${tx.slice(0, 4)}…${tx.slice(-4)}`}
          {stateText(h)}
        </small>
      </span>
      <b className={tone(h)}>{dep ? '+' : '−'}{gram(Math.abs(h.amount))}</b>
    </div>
  )
}

export default function VaultReceipts({ items }) {
  return (
    <div className="hqv-paper">
      <div className="hqv-paper-h"><span>RECEIPTS</span><span>{items.length}</span></div>
      {items.map(h => <Receipt key={h.id} h={h} />)}
    </div>
  )
}
