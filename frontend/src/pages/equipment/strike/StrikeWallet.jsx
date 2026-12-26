import { useEffect, useState } from 'react'
import { useWalletAddress, walletProof } from '../../../lib/ton'
import { vaultWallet, gram } from '../../../api/vault'
import VaultSheet from '../../hq/components/VaultSheet'
import WalletSheet from '../../hq/components/WalletSheet'
import { short } from '../../hq/components/vaultText'

/* Пополнение прямо в Bot Buy (27.12.2026): человек без денег раньше заполнял заявку и не знал, где этот Vault.
   steps — три шага вместо формы; open — шторка: кошелёк не подключён — выбор кошелька, подключён — сумма.
   Деньги дошли — StrikeScreen сам закрывает шторку и показывает форму. */
export default function StrikeWallet({ steps, open, need, onOpen, onClose, onSkip, onBalance }) {
  const address = useWalletAddress()
  const [vault, setVault] = useState(null)         // ответ кассира для ЭТОГО адреса
  const [offline, setOffline] = useState(false)
  const [linking, setLinking] = useState(false)    // шаг 1: только подключить, сумму спросим следующим нажатием
  const wanted = open && !!address

  useEffect(() => {
    if (!wanted) return
    let alive = true
    vaultWallet(address, walletProof()).then(v => { if (alive) { setVault({ ...v, for: address }); setOffline(false) } })
      .catch(() => alive && setOffline(true))
    return () => { alive = false }
  }, [wanted, address])

  const close = () => { setVault(null); setOffline(false); onClose() }
  const press = () => { setLinking(!address); if (address) onOpen() }
  return (
    <>
      {steps && <Steps address={address} onPress={press} onSkip={onSkip} />}
      {!address && (linking || open) && <WalletSheet onClose={() => { setLinking(false); if (open) close() }} />}
      {wanted && vault?.for === address && (
        <VaultSheet address={address} initial={vault} startMode="in" startAmount={need ? gram(need).replaceAll(',', '') : ''}
          onBalance={onBalance} onClose={close} />
      )}
      {wanted && offline && !vault && <p className="stk-note warn" role="alert">Vault is offline. Try again in a minute.</p>}
    </>
  )
}

function Steps({ address, onPress, onSkip }) {
  const rows = [
    address ? ['Wallet connected', short(address)] : ['Connect your TON wallet', 'Takes a moment'],
    ['Top up your Vault', 'Send GRAM from your wallet'],
    ['Create an order', 'The bot finds the gift and buys it'],
  ]
  const now = address ? 1 : 0
  return (
    <>
      <p className="stk-say">
        <b>{address ? '> almost there' : '> vault is empty'}</b>
        <span>{address ? 'Top up, then pick a gift' : 'Three steps and I start buying'}</span>
      </p>
      <ol className="stk-steps">
        {rows.map(([title, text], i) => (
          <li key={title} className={i < now ? 'ok' : i === now ? 'on' : ''} aria-current={i === now ? 'step' : undefined}>
            <i>{i < now ? '✓' : i + 1}</i><span><b>{title}</b>{text}</span>
          </li>
        ))}
      </ol>
      <button className="stk-arm" onClick={onPress}>{address ? 'TOP UP' : 'CONNECT WALLET'}</button>
      <p className="stk-safe">Didn’t spend it? Withdraw it back to your wallet.</p>
      <button className="stk-later" onClick={onSkip}>Set up an order first</button>
    </>
  )
}
