// Маркеты в одном месте (24.12.2026), порядок — как показываем. На сервере такой же список: markets.py.
export const MARKETS = ['GetGems', 'MRKT', 'Portals', 'Fragment', 'Telegram']

// где умеет покупать Autobuy: [имя у кассира, название]; какие работают сейчас — говорит сам кассир
export const AUTOBUY_MARKETS = ['Portals', 'GetGems', 'MRKT', 'Telegram'].map(name => [name.toLowerCase(), name])

/** Лот маркета Telegram за звёзды: сколько звёзд (на карточке цена в них); за TON — null. */
export function starsPrice({ marketplace, attributes: a }) {
  return marketplace === 'Telegram' && !a?.tg_ton_only && a?.tg_stars ? Number(a.tg_stars) : null
}
