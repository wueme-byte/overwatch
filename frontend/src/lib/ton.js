// Кошелёк TON (TON Connect, 20.12.2026). Только «движок» @tonconnect/sdk (~43 КБ gzip) —
// окно выбора кошелька своё, в стиле Overwatch (pages/hq/components/WalletSheet.jsx).
// Готовое окно @tonconnect/ui весило ~217 КБ gzip — владелец: «ужас».
//
// Сеанс хранится в localStorage (так делает сам SDK): закрыл приложение и открыл — кошелёк
// остаётся подключён. У каждого аккаунта Telegram — свой сеанс (walletStore.js).
// Манифест (название и иконка Overwatch в кошельке) кошелёк скачивает
// с сайта сам, поэтому адрес всегда боевой.
import { useSyncExternalStore } from 'react'
import { TonConnect, isTelegramUrl, isWalletInfoRemote, toUserFriendlyAddress } from '@tonconnect/sdk'
import { walletStore } from './walletStore'

export const TREASURY = 'UQAfj2KY7X38d6JZ0pFD4Wz9Knke8ofQApbHK80_Oi_dc3Gx'      // казна Vault
const MANIFEST = 'https://overwatchgifts.help/tonconnect-manifest.json'

// Порядок в окне: сначала эти (Telegram Wallet — первым), остальные — под «More wallets»
export const TOP = ['telegram-wallet', 'tonkeeper', 'mytonwallet', 'tonhub']

let connector = null
function ton() {
  if (!connector) {
    connector = new TonConnect({ manifestUrl: MANIFEST, storage: walletStore(window.Telegram?.WebApp?.initDataUnsafe?.user?.id) })
    connector.restoreConnection().catch(() => { /* сеанса нет или кошелёк его закрыл */ })
    watchReturn()
  }
  return connector
}

// 21.12.2026 (владелец: «нажимаю Keeper — ничего, обновлю страницу — подключился»):
// пока человек подтверждает в кошельке, iPhone усыпляет мини-апп и канал моста, по которому
// кошелёк присылает ответ, тихо рвётся. Telegram при этом не всегда шлёт visibilitychange,
// поэтому SDK сам канал не переоткрывает. Ответ кошелька мост хранит несколько минут —
// стоит переоткрыть канал (SDK продолжит с последнего события), и подключение дойдёт.
// Переоткрываем, когда человек вернулся (activated / focus / видимость / касание) и пока
// ждём ответа после нажатия на кошелёк — ещё и раз в 4 с, не дольше 3 минут.
let waitingSince = 0
const WAIT_MS = 3 * 60 * 1000

function waiting() {
  return waitingSince && Date.now() - waitingSince < WAIT_MS
}

let lastKick = 0
function kick() {
  const c = connector
  if (!c || Date.now() - lastKick < 1500) return
  if (c.connected && !sending) return
  lastKick = Date.now()
  c.unPauseConnection().catch(() => { /* мост недоступен — попробуем при следующем возвращении */ })
}

let sending = false          // ждём подтверждения перевода (пополнение) — канал тоже нужен живым

function watchReturn() {
  const back = () => { if (waiting() || sending) kick() }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) back() })
  window.addEventListener('focus', back)
  window.addEventListener('pageshow', back)
  window.addEventListener('pointerdown', back, { passive: true })
  try { window.Telegram?.WebApp?.onEvent?.('activated', back) } catch { /* старый Telegram */ }
  setInterval(() => { if (!document.hidden && (waiting() || sending)) kick() }, 4000)
}

function addressOf(wallet) {
  const raw = wallet?.account?.address
  return raw ? toUserFriendlyAddress(raw, wallet.account.chain === '-3') : ''
}

// Адрес подключённого кошелька (UQ…) или '' — обновляется сам при подключении/отключении.
// 21.12: useSyncExternalStore, а не useState+событие: кошелёк восстанавливается из памяти почти
// мгновенно и мог успеть «подключиться» до того, как экран подписался, — событие терялось, и
// в Portfolio висело CONNECT WALLET до перезагрузки. Теперь экран сверяет текущее состояние сам.
const subscribe = cb => ton().onStatusChange(w => { if (w) waitingSince = 0; cb() }, () => cb())
const snapshot = () => addressOf(ton().wallet)
export function useWalletAddress() {
  return useSyncExternalStore(subscribe, snapshot)
}

// Подпись, которой кошелёк при подключении подтвердил, что он этого человека (проверяет кассир,
// vault/walletproof.py); null — подключали без неё
export function walletProof() {
  const w = ton().wallet
  const item = w?.connectItems?.tonProof
  if (!item || !('proof' in item)) return null
  return { proof: item.proof, public_key: w.account.publicKey, state_init: w.account.walletStateInit }
}

// Список кошельков (с сервера TON; SDK кэширует) — только те, что подключаются по ссылке
export async function walletList() {
  const all = (await ton().getWallets()).filter(isWalletInfoRemote)
  const rank = w => { const i = TOP.indexOf(w.appName); return i < 0 ? 99 : i }
  return all.sort((a, b) => rank(a) - rank(b))
}

// Открыть кошелёк для подключения. Ссылки t.me — внутри Telegram, остальные — наружу;
// ret=back: после подтверждения кошелёк возвращает человека обратно в Telegram.
// proof — строка с сервера (vaultProof): кошелёк подпишет её тем же нажатием, лишних шагов нет.
export function connectWallet(w, proof) {
  const c = ton()
  if (c.connected) return
  waitingSince = Date.now()
  let link = c.connect({ universalLink: w.universalLink, bridgeUrl: w.bridgeUrl }, proof ? { tonProof: proof } : undefined)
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
  // адрес казны вшит в приложение: взломанный сервер не подставит свой (аудит, 26.12.2026)
  if (treasury !== TREASURY) return Promise.reject(Object.assign(new Error('treasury'), { code: 'treasury_changed' }))
  sending = true
  return ton().sendTransaction({
    validUntil: Math.floor(Date.now() / 1000) + 300,
    messages: [{ address: treasury, amount: String(nano), payload }],
  }, { onRequestSent: () => { openConnected() } }).finally(() => { sending = false })
}

export function disconnectWallet() {
  return ton().disconnect().catch(() => { /* уже отключён */ })
}

// Сколько GRAM в подключённом кошельке (нано) — для кнопки MAX в пополнении Vault.
// Публичный toncenter, без ключа (1 запрос в секунду с одного адреса — нам хватает). Сбой — null.
export async function walletBalance(address) {
  try {
    const r = await fetch(`https://toncenter.com/api/v3/walletInformation?address=${encodeURIComponent(address)}&use_v2=false`)
    if (!r.ok) return null
    return Number((await r.json()).balance) || 0
  } catch {
    return null
  }
}
