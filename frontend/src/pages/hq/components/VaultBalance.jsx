import { gram } from '../../../api/vault'
import gramLogo from '../../../assets/markets/gram.png'
import { Down, Plus } from './VaultIcons'

const EMPTY = { in: 0, out: 0, fees: 0, bought: 0 }

/* Vault, первый экран: баланс, итоги за всё время (считает кассир — ledger.totals) и две кнопки. */
export default function VaultBalance({ v, onOpen }) {
  const sum = v.totals || EMPTY
  return (
    <>
      <div className="hqv-screen">
        <small>&gt; BALANCE</small>
        <div className="hqv-big">
          <span>{gram(v.balance)}</span>
          <img src={gramLogo} alt="GRAM" />
          <i className="hqv-cur" aria-hidden="true" />
        </div>
        <div className="hqv-stats">
          <span>IN <b className="in">+{gram(sum.in)}</b></span>
          <span>OUT <b>−{gram(sum.out)}</b></span>
          {sum.bought > 0 && <span>GIFTS <b>−{gram(sum.bought)}</b></span>}
          <span>FEES <b>{gram(sum.fees)}</b></span>
        </div>
      </div>
      <div className="hqv-acts">
        <button className="hqv-btn solid" onClick={() => onOpen('in')}>[ <Plus /> TOP UP ]</button>
        <button className="hqv-btn" onClick={() => onOpen('out')}>[ <Down /> WITHDRAW ]</button>
      </div>
    </>
  )
}
