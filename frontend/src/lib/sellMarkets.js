// Куда предлагаем продать подарок (кнопка SELL в Portfolio, 14.12.2026).
// Сюда — реферальные ссылки владельца: поменять url у маркета, больше ничего трогать не нужно.
// Telegram — не реферальная: открывает сам подарок, продать его можно прямо оттуда.
// Как выглядит карта каждого маркета — pages/hq/components/MarketArt.jsx.
export const SELL_MARKETS = [
  { id: 'Telegram', name: 'Telegram', tag: 'OFFICIAL', url: gift => `https://t.me/nft/${gift.slug}` },
  { id: 'Portals', name: 'Portals', tag: 'MARKET', url: () => 'https://t.me/portals/market?startapp=dc1lu2-ref_gameXxhy-to_games' },
  // рефки Portals и MRKT открывают их игры, а не сам маркет — решение владельца 14.12: оставить так
  { id: 'MRKT', name: 'MRKT', tag: 'MARKET', url: () => 'https://t.me/mrkt/app?startapp=2040212139and768openpvpand768utm_event=cboy_event_2040212139' },
]
