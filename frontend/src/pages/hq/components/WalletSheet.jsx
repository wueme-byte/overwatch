import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import useSheetDrag from '../../../hooks/useSheetDrag'
import { TOP, walletList, connectWallet } from '../../../lib/ton'

/* Своё окно «Connect wallet» (20.12.2026) вместо готового окна TON Connect: легче в 5 раз
   и в стиле Portfolio. Сверху — популярные кошельки (Telegram Wallet первым), остальные —
   под «MORE WALLETS». Тап — открывается кошелёк; подключился — шторка закрывается сама
   (её закрывает WalletButton, когда появляется адрес). Смахнуть вниз — закрыть. */
export default function WalletSheet({ onClose }) {
  const sheetRef = useRef(null)
  const backdropRef = useRef(null)
  useSheetDrag(sheetRef, onClose, backdropRef)
  const [wallets, setWallets] = useState(null)
  const [more, setMore] = useState(false)
  const [opening, setOpening] = useState('')
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let alive = true
    walletList().then(w => alive && setWallets(w)).catch(() => alive && setFailed(true))
    return () => { alive = false }
  }, [])

  const top = (wallets || []).filter(w => TOP.includes(w.appName))
  const rest = (wallets || []).filter(w => !TOP.includes(w.appName))
  const pick = w => { setOpening(w.appName); connectWallet(w) }

  const row = w => (
    <button key={w.appName} className={`hqk-row${w.appName === 'telegram-wallet' ? ' tg' : ''}`} onClick={() => pick(w)}>
      <img src={w.imageUrl} alt="" width="36" height="36" />
      <b>{w.name}</b>
      {opening === w.appName ? <em>OPENING…</em>
        : w.appName === 'telegram-wallet' ? <em>IN TELEGRAM</em> : null}
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
    </button>
  )

  return createPortal(
    <div className="hqk">
      <button ref={backdropRef} className="hqk-bd" aria-label="Close" onClick={onClose} />
      <div ref={sheetRef} className="hqk-sheet" role="dialog" aria-label="Connect wallet">
        <i className="hqk-grip" aria-hidden="true" />
        <div className="hqk-head">
          <b>CONNECT WALLET</b>
          <small>PICK YOUR TON WALLET</small>
        </div>
        {failed && <p className="hqk-note">Couldn’t load wallets. Check the connection and try again.</p>}
        {!wallets && !failed && <p className="hqk-note">LOADING…</p>}
        {top.map(row)}
        {rest.length > 0 && !more && (
          <button className="hqk-more" onClick={() => setMore(true)}>MORE WALLETS · {rest.length}</button>
        )}
        {more && rest.map(row)}
      </div>
    </div>,
    document.body,
  )
}
