// Что показать о каждом инструменте при выборе (ToolPicker) и какие у него настройки (ToolConfig).
// 11.12.2026, макет «+ Добавить инструмент» (смесь A и B).
// 21.12.2026, макет «Инструменты: проще» (холст Overwatch): вместо трёх шагов — картинка-сценка
// (ToolScene), подзаголовок и одна фраза простыми словами; пример — как сообщение бота.
// Тексты карточки — toolText.js (7 языков), надписи настройки — cfgText.js (EN/RU/UK).
//   example — пример срабатывания (как придёт в боте): номер и цена, без перевода
//   config  — поля настройки: collection (выбор одной коллекции), models (модели коллекции из of),
//             rarest (что поймает Rares в коллекции из of — RarePreview, только показ),
//             backdrops (фоны коллекции из of), seg (один из двух, крупно); when — показывать ли поле,
//             chips (одно из), multi (несколько из), price (своя цена в GRAM)
//   search  — настраивается в Search («Overwatch this search»), шторки нет
//   server  — у инструмента есть наблюдатель на сервере (12.12: Under model, Black hunter,
//             Rares, Numbers, Floor drop, Arbitrage — комиссии маркетов в watch_match.SELL_NET).
//             Тексты выверены с тем, что инструменты реально делают (без «мгновенно»,
//             «раньше всех» и т. п.)

import { MARKETS } from '../../lib/markets'

const markets = { key: 'markets', type: 'multi', options: MARKETS, value: MARKETS }

export const TOOL_INFO = {
  sniper: { example: ['Durov’s Cap #1204 · Pink', '112 GRAM · your price 120'], search: true },
  target: { example: ['Hoarse Horse #8527 · MRKT', '▼ 15.2 → 13.9 GRAM (−9%)'], search: true },
  model: {
    example: ['Hoarse Horse #8527', '11.6 GRAM · same model from 14.6 (−20%)'],
    server: true,
    config: [
      { key: 'collection', type: 'collection' },
      // 13.12: те же модели, что в Search; ничего не выбрано — все модели
      // 27.12: «дешевле других на том же фоне» — просьба пользователя; сервер — params.by
      { key: 'by', type: 'seg', options: ['model', 'backdrop'], value: 'model' },
      { key: 'models', type: 'models', of: 'collection', when: v => v.by !== 'backdrop' },
      { key: 'backdrops', type: 'backdrops', of: 'collection', when: v => v.by === 'backdrop' },
      { key: 'under', type: 'chips', options: ['10%', '20%', '30%'], value: '10%' },
      markets,
    ],
  },
  arb: {
    example: ['Vice Cream #3310 · 9.20 on MRKT', 'Portals from 10.40 · +11% after fees'],
    server: true,
    // одна коллекция на слежку: «все коллекции» съели бы лимит GetGems (12.12)
    config: [
      { key: 'collection', type: 'collection' },
      { key: 'gap', type: 'chips', options: ['5%', '8%', '12%'], value: '8%' },
      // значения «5 TON» понимает сервер (routes/watches.py); на экране — GRAM (labels в cfgText.js)
      { key: 'minPrice', type: 'chips', options: ['Any', '5 TON', '20 TON'], value: 'Any' },
      markets,
    ],
  },
  rares: {
    example: ['Hoarse Horse #2210 · model 0.5%', '48 GRAM · this model usually 100'],
    server: true,
    config: [
      { key: 'collection', type: 'collection' },
      // 12.12: две самые редкие категории коллекции — сервер берёт сами, здесь только показ (RarePreview)
      { key: 'rarest', type: 'rarest', of: 'collection' },
      // 13.12: +10 % почти никогда не срабатывал — минимум +20 %
      { key: 'over', type: 'chips', options: ['20%', '40%', '60%'], value: '40%' },
      markets,
    ],
  },
  black: {
    example: ['Vice Cream #4810 · Onyx Black', '28.0 GRAM · other blacks from 33.1'],
    server: true,
    config: [
      { key: 'collection', type: 'collection' },
      { key: 'backdrops', type: 'multi', options: ['Black', 'Onyx Black'], value: ['Black', 'Onyx Black'] },
      // 13.12: дешевле других чёрных (было «близко к флору коллекции» — чёрные стоят в разы дороже, не срабатывало)
      { key: 'under', type: 'chips', options: ['10%', '15%', '25%'], value: '15%' },
      markets,
    ],
  },
  dip: {
    example: ['Vice Creams · cheapest 7.90 → 6.95', '−12% in the last hour'],
    server: true,
    config: [
      { key: 'collection', type: 'collection' },
      { key: 'drop', type: 'chips', options: ['5%', '10%', '20%'], value: '10%' },
      { key: 'window', type: 'chips', options: ['15 min', '1 hour', '24 hours'], value: '1 hour' },
    ],
  },
  numbers: {
    example: ['Durov’s Cap #777', '240 GRAM · your max 300'],
    server: true,
    config: [
      { key: 'collection', type: 'collection' },
      // значения — как на сервере (routes/watches.py); на кнопках — примеры (cfgText.js)
      { key: 'patterns', type: 'multi', options: ['#1–#100', '777-style', 'Round 1000s', 'Mirror 1221', 'Double 301301'], value: ['#1–#100', '777-style'] },
      { key: 'maxPrice', type: 'price' },
    ],
  },
}

// ── Языки (флажки справа вверху карточки, 11.12.2026; украинский — 21.12) ─────────────
// Переведены подзаголовок, описание, подпись картинки и кнопки; названия инструментов и пример
// срабатывания (номер, цена) — как есть. Арабский и персидский — справа налево (rtl).
export const LANGS = [
  { id: 'en', flag: '🇬🇧', name: 'English' },
  { id: 'ru', flag: '🇷🇺', name: 'Русский' },
  { id: 'uk', flag: '🇺🇦', name: 'Українська' },
  { id: 'zh', flag: '🇨🇳', name: '中文' },
  { id: 'tr', flag: '🇹🇷', name: 'Türkçe' },
  { id: 'ar', flag: '🇸🇦', name: 'العربية', rtl: true },
  { id: 'fa', flag: '🇮🇷', name: 'فارسی', rtl: true },
]

const LANG_KEY = 'ow:lang'

/** Язык карточек: выбранный раньше, иначе язык Telegram, иначе английский. */
export function initialLang() {
  try {
    const saved = localStorage.getItem(LANG_KEY)
    if (LANGS.some(l => l.id === saved)) return saved
  } catch { /* приватный режим */ }
  const code = (window.Telegram?.WebApp?.initDataUnsafe?.user?.language_code || '').slice(0, 2)
  return LANGS.some(l => l.id === code) ? code : 'en'
}

export function saveLang(id) {
  try { localStorage.setItem(LANG_KEY, id) } catch { /* приватный режим */ }
}
