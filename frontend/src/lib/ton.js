// Кошелёк TON (TON Connect, 20.12.2026). Только «движок» @tonconnect/sdk (~43 КБ gzip) —
// окно выбора кошелька своё, в стиле Overwatch (pages/hq/components/WalletSheet.jsx).
// Готовое окно @tonconnect/ui весило ~217 КБ gzip — владелец: «ужас».
//
// Сеанс хранится в localStorage (так делает сам SDK): закрыл приложение и открыл — кошелёк
// остаётся подключён. Манифест (название и иконка Overwatch в кошельке) кошелёк скачивает
// с сайта сам, поэтому адрес всегда боевой.
import { useEffect, useState } from 'react'
import { TonConnect, isTelegramUrl, isWalletInfoRemote, toUserFriendlyAddress } from '@tonconnect/sdk'

const MANIFEST = 'https://overwatchgifts.help/tonconnect-manifest.json'

// Порядок в окне: сначала эти (Telegram Wallet — первым), остальные — под «More wallets»
export const TOP = ['telegram-wallet', 'tonkeeper', 'mytonwallet', 'tonhub']

let connector = null
function ton() {
  if (!connector) {
    connector = new TonConnect({ manifestUrl: MANIFEST })
    connector.restoreConnection().catch(() => { /* сеанса нет или кошелёк его закрыл */ })
  }
  return connector
}

function addressOf(wallet) {
  const raw = wallet?.account?.address
  return raw ? toUserFriendlyAddress(raw, wallet.account.chain === '-3') : ''
}

// Адрес подключённого кошелька (UQ…) или '' — обновляется сам при подключении/отключении
export function useWalletAddress() {
  const c = ton()
  const [addr, setAddr] = useState(() => addressOf(c.wallet))
  useEffect(() => c.onStatusChange(w => setAddr(addressOf(w)), () => {}), [c])
  return addr
}

// Список кошельков (с сервера TON; SDK кэширует) — только те, что подключаются по ссылке
export async function walletList() {
  const all = (await ton().getWallets()).filter(isWalletInfoRemote)
  const rank = w => { const i = TOP.indexOf(w.appName); return i < 0 ? 99 : i }
  return all.sort((a, b) => rank(a) - rank(b))
}

// Открыть кошелёк для подключения. Ссылки t.me — внутри Telegram, остальные — наружу;
// ret=back: после подтверждения кошелёк возвращает человека обратно в Telegram.
export function connectWallet(w) {
  const c = ton()
  if (c.connected) return
  let link = c.connect({ universalLink: w.universalLink, bridgeUrl: w.bridgeUrl })
  const tg = window.Telegram?.WebApp
  if (isTelegramUrl(link)) {
    if (tg?.openTelegramLink) tg.openTelegramLink(link)
    else window.location.href = link
    return
  }
  const u = new URL(link)
  u.searchParams.set('ret', 'back')
  link = u.toString()
  if (tg?.openLink) tg.openLink(link)
  else window.open(link, '_blank', 'noopener')
}

// Открыть подключённый кошелёк, чтобы человек подтвердил запрос (SDK шлёт его через мост,
// а сам кошелёк не открывает — это делаем мы, как при подключении)
async function openConnected() {
  const name = ton().wallet?.device?.appName
  const w = (await walletList()).find(x => x.appName.toLowerCase() === String(name).toLowerCase())
  if (!w) return
  const tg = window.Telegram?.WebApp
  if (isTelegramUrl(w.universalLink)) {
    if (tg?.openTelegramLink) tg.openTelegramLink(w.universalLink)
    else window.location.href = w.universalLink
  } else if (tg?.openLink) tg.openLink(w.universalLink)
  else window.open(w.universalLink, '_blank', 'noopener')
}

// Пополнить Vault: перевод nano GRAM на казну с личным кодом в комментарии (payload с сервера).
// Возвращается, когда человек подтвердил в кошельке; отказ — ошибка.
export function sendToTreasury(treasury, nano, payload) {
  return ton().sendTransaction({
    validUntil: Math.floor(Date.now() / 1000) + 300,
    messages: [{ address: treasury, amount: String(nano), payload }],
  }, { onRequestSent: () => { openConnected() } })
}

export function disconnectWallet() {
  return ton().disconnect().catch(() => { /* уже отключён */ })
}
