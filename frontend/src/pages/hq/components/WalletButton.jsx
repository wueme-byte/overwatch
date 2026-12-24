import { useEffect, useState } from 'react'
import { useWalletAddress, disconnectWallet, walletProof } from '../../../lib/ton'
import { vaultWallet, gram } from '../../../api/vault'
import WalletSheet from './WalletSheet'
import VaultSheet from './VaultSheet'
import gramLogo from '../../../assets/markets/gram.png'

/* Кошелёк в Portfolio (20.12.2026): справа под логином, напротив VALUE/COUNT (место выбрал владелец).
   Не подключён — «CONNECT WALLET», нажатие открывает своё окно выбора кошелька (WalletSheet).
   Подключён и Vault открыт этому человеку — на плашке баланс (нажатие — Vault) и «+» (сразу пополнение).
   Подключён, Vault ещё закрыт (бета) — короткий адрес; нажатие спрашивает «DISCONNECT?».
   Грузится отдельным куском (lazy в hq/index.jsx) — кольцо его не ждёт. */
function short(a) {
  return a.length > 10 ? `${a.slice(0, 4)}…${a.slice(-4)}` : a
}

export const WalletIcon = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 7.5A2.5 2.5 0 015.5 5H18v3" />
    <path d="M3 7.5V18a1.5 1.5 0 001.5 1.5H20V8H5.5A2.5 2.5 0 013 7.5z" />
    <circle cx="16.5" cy="13.8" r="1.2" fill="currentColor" />
  </svg>
)

export default function WalletButton() {
  const address = useWalletAddress()
  const [sheet, setSheet] = useState(false)
  const [ask, setAsk] = useState(false)
  const [vault, setVault] = useState(null)        // ответ кассира для ЭТОГО адреса; null — Vault закрыт/нет связи
  const [open, setOpen] = useState(null)         // null — закрыт; 'view' — просто Vault; 'in' — сразу пополнение

  // подключил кошелёк — сообщаем кассиру, куда выводить; он же отдаёт баланс
  useEffect(() => {
    if (!address) return
    let alive = true
    vaultWallet(address, walletProof()).then(v => alive && setVault({ ...v, for: address })).catch(() => {})
    return () => { alive = false }
  }, [address])

  if (!address) {
    return (
      <>
        <button className="hq-wallet" onClick={() => setSheet(true)}>
          <WalletIcon />CONNECT WALLET
        </button>
        {/* подключился — эта ветка не рисуется, шторка исчезает сама */}
        {sheet && <WalletSheet onClose={() => setSheet(false)} />}
      </>
    )
  }
  if (vault?.for === address) {
    return (
      <>
        {/* вариант D (21.12, выбор владельца): баланс + рядом «+» — пополнить в один тап */}
        <span className="hq-vault">
          <button className="hq-wallet on" onClick={() => setOpen('view')} aria-label="Vault">
            <WalletIcon /><span>{gram(vault.balance)}</span><img className="hq-wallet-gem" src={gramLogo} alt="" />
          </button>
          <button className="hq-wallet-plus" onClick={() => setOpen('in')} aria-label="Top up Vault">+</button>
        </span>
        {open && <VaultSheet address={address} initial={vault} startMode={open === 'in' ? 'in' : null}
          onClose={() => { setOpen(null); setSheet(false); vaultWallet(address, walletProof()).then(v => setVault({ ...v, for: address })).catch(() => {}) }} />}
      </>
    )
  }
  if (ask) {
    return (
      <button className="hq-wallet off" onClick={() => { setAsk(false); setSheet(false); disconnectWallet() }} onBlur={() => setAsk(false)} autoFocus>
        DISCONNECT?
      </button>
    )
  }
  return (
    <button className="hq-wallet on" onClick={() => setAsk(true)} aria-label={`Wallet ${address}`}>
      <WalletIcon /><span>{short(address)}</span>
    </button>
  )
}
