// Куда предлагаем продать подарок (кнопка SELL в Portfolio, 14.12.2026).
// Сюда — реферальные ссылки владельца: поменять url у маркета, больше ничего трогать не нужно.
// Telegram — не реферальная: открывает сам подарок, продать его можно прямо оттуда.
import mrktLogo from '../assets/markets/mrkt.jpg'
import portalsLogo from '../assets/markets/portals.png'
import telegramLogo from '../assets/markets/telegram.svg'

export const SELL_MARKETS = [
  { id: 'Telegram', name: 'Telegram', note: 'Sell right from your profile', logo: telegramLogo,
    url: gift => `https://t.me/nft/${gift.slug}` },
  { id: 'Portals', name: 'Portals', note: 'Gift marketplace', logo: portalsLogo,
    url: () => 'https://t.me/portals/market' },
  { id: 'MRKT', name: 'MRKT', note: 'Gift marketplace', logo: mrktLogo,
    url: () => 'https://t.me/mrkt/app' },
]
