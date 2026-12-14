// Куда предлагаем продать подарок (кнопка SELL в Portfolio, 14.12.2026).
// Сюда — реферальные ссылки владельца: поменять url у маркета, больше ничего трогать не нужно.
// art — картинка маркета во всю карту (их фирменные: лягушка Portals, новогодний MRKT), иначе logo.
// Telegram — не реферальная: открывает сам подарок, продать его можно прямо оттуда.
import mrktArt from '../assets/markets/mrkt-card.jpg'
import portalsArt from '../assets/markets/portals-card.jpg'
import telegramLogo from '../assets/markets/telegram.svg'

export const SELL_MARKETS = [
  { id: 'Telegram', name: 'Telegram', tag: 'OFFICIAL', logo: telegramLogo,
    url: gift => `https://t.me/nft/${gift.slug}` },
  { id: 'Portals', name: 'Portals', tag: 'MARKET', art: portalsArt,
    url: () => 'https://t.me/portals/market' },
  { id: 'MRKT', name: 'MRKT', tag: 'MARKET', art: mrktArt,
    url: () => 'https://t.me/mrkt/app' },
]
