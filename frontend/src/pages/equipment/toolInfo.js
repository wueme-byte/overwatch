// Что показать о каждом инструменте при выборе (ToolPicker) и какие у него настройки (ToolConfig).
// 11.12.2026, макет «+ Добавить инструмент» (смесь A и B).
//   about   — что делает, одной фразой
//   steps   — как работает, 3 шага
//   example — пример срабатывания (как придёт в боте)
//   config  — поля настройки: collection (выбор коллекции, all — можно «все»),
//             chips (одно из), multi (несколько из), price (своя цена в TON)
//   search  — настраивается в Search («Overwatch this search»), шторки нет
// Серверной части пока нет ни у кого, кроме Sniper (это и есть «Overwatch this search»):
// остальные сохраняют настройки и включаются, когда для них появится наблюдатель.

const MARKETS = ['GetGems', 'MRKT', 'Portals', 'Fragment', 'Telegram']
const markets = { key: 'markets', label: 'Markets', type: 'multi', options: MARKETS, value: MARKETS }

export const TOOL_INFO = {
  sniper: {
    about: 'Pings you the moment a lot you want shows up at your price — your saved search, watched 24/7.',
    steps: ['Pick a collection, models and backdrops in Search', 'Tap “Overwatch this search” and set your price', 'The bot pings you with Open lot · Pause · Stop'],
    example: ['Myth Mask #52871 · Pink Crush', '11.60 TON · your price 12.00'],
    search: true,
  },
  model: {
    about: 'Pings you when a gift is listed cheaper than the floor of its own model — usually a seller’s mistake or a rush sale.',
    steps: ['We keep the floor of every model, every 15 min', 'A lot is listed under its model floor by your %', 'The bot pings you with Open lot · Pause · Stop'],
    example: ['Myth Mask #52871 · Pink Crush', '11.40 TON · model floor 12.40 (−8%)'],
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'under', label: 'Cheaper than model floor by', type: 'chips', options: ['5%', '8%', '12%'], value: '8%' },
      { key: 'minLots', label: 'Only models with', type: 'chips', options: ['3+ lots on sale', 'Any'], value: '3+ lots on sale' },
      markets,
    ],
  },
  arb: {
    about: 'Pings you when a gift is cheaper on one market than its floor on another — buy here, list there.',
    steps: ['We see all 5 markets at once', 'A lot is under another market’s floor after fees', 'The bot shows both prices and the gap'],
    example: ['Toy Bear #4410 · 9.20 on MRKT', 'floor on Portals 10.40 · +11% after fees'],
    config: [
      { key: 'collection', label: 'Collections', type: 'collection', all: true },
      { key: 'gap', label: 'Gap after fees at least', type: 'chips', options: ['5%', '8%', '12%'], value: '8%' },
      { key: 'minPrice', label: 'Lot price from', type: 'chips', options: ['Any', '5 TON', '20 TON'], value: 'Any' },
      markets,
    ],
  },
  rares: {
    about: 'Pings you when a rare model shows up close to the collection floor.',
    steps: ['We know how rare every model is', 'A rare model is listed near the floor', 'The bot pings with its rarity and price'],
    example: ['Myth Mask #9001 · Dark Knight 0.1%', '13.10 TON · floor 11.99 (+9%)'],
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'rarity', label: 'Rarity', type: 'chips', options: ['≤ 0.5%', '≤ 1%', '≤ 2%', 'Crafted'], value: '≤ 1%' },
      { key: 'over', label: 'Not pricier than floor by', type: 'chips', options: ['10%', '30%', '50%'], value: '30%' },
      markets,
    ],
  },
  black: {
    about: 'Pings you when a gift on a Black or Onyx Black backdrop is sold at a regular price.',
    steps: ['We track the floor of every backdrop', 'A black-backdrop lot is close to the regular floor', 'The bot pings before anyone notices'],
    example: ['Plush Pepe #1204 · Onyx Black', '41.0 TON · floor 38.5 (+6%)'],
    config: [
      { key: 'collection', label: 'Collections', type: 'collection', all: true },
      { key: 'backdrops', label: 'Backdrops', type: 'multi', options: ['Black', 'Onyx Black'], value: ['Black', 'Onyx Black'] },
      { key: 'over', label: 'Not pricier than floor by', type: 'chips', options: ['10%', '20%', '30%'], value: '20%' },
      markets,
    ],
  },
  dip: {
    about: 'Pings you when a collection floor drops fast — someone is dumping, buy the dip.',
    steps: ['We watch every collection floor', 'It drops by your % within your window', 'The bot pings with the new floor'],
    example: ['Vice Creams floor 7.90 → 6.95', '−12% in the last hour'],
    config: [
      { key: 'collection', label: 'Collections', type: 'collection', all: true },
      { key: 'drop', label: 'Floor drops by', type: 'chips', options: ['5%', '10%', '20%'], value: '10%' },
      { key: 'window', label: 'Within', type: 'chips', options: ['15 min', '1 hour', '24 hours'], value: '1 hour' },
    ],
  },
  numbers: {
    about: 'Pings you when a gift with a special number is listed — #1, #777, #1000 and the like.',
    steps: ['You pick the number patterns', 'A lot with that number shows up', 'The bot pings with its number and price'],
    example: ['Bonded Ring #777', '24.0 TON · floor 21.5'],
    config: [
      { key: 'collection', label: 'Collections', type: 'collection', all: true },
      { key: 'patterns', label: 'Numbers', type: 'multi', options: ['#1–#100', '777-style', 'Round 1000s', 'Mirror 1221'], value: ['#1–#100', '777-style'] },
      { key: 'maxPrice', label: 'At most', type: 'price' },
    ],
  },
}
