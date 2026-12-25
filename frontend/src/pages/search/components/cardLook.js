// Как выглядит карточка лота: цвета маркетов, шрифт цены, «резиновые» бейджи, фоны.
// Только данные и функции стиля; компоненты оформления — в CardDecor.jsx.
// (04.12.2026: вынесено из ListingCard.jsx — там вид смешивался с разметкой и анимациями.)
import getgemsLogo from '../../../assets/markets/getgems.png'
import portalsLogo from '../../../assets/markets/portals.png'
import getgemsPattern from '../../../assets/markets/getgems-pattern.jpg'
import portalsPattern from '../../../assets/markets/portals-pattern.png'
import mrktPattern from '../../../assets/markets/mrkt-pattern.png'
import telegramLogo from '../../../assets/markets/telegram.svg'
import telegramPattern from '../../../assets/markets/telegram-pattern.svg'
import fragmentLogo from '../../../assets/markets/fragment.svg'
import fragmentPattern from '../../../assets/markets/fragment-pattern.svg'
import { rarityColor } from '../../../lib/rarity'

// Фирменный стиль площадок (цвета сняты с их логотипов).
// Маркет обозначают полоска слева, лёгкий оттенок фона и бейдж под ценой.
// Полоска — цвет rgb, если у маркета не задан свой stripe.
// MRKT и Portals приходят через GetGems (ExternalSale) с прямой ссылкой на лот.
export const MARKETS = {
  GetGems: {
    rgb: '56,170,250',
    badge: { top: '#7cceff', bottom: '#1288e8', edge: '#0a5fa8', color: '#ffffff' },
    logo: getgemsLogo,
    // толпа персонажей — сама по себе узор, тянем как текстуру
    pattern: { src: getgemsPattern, size: 150, opacity: 0.16, brick: false },
  },
  Portals: {
    rgb: '37,99,235',
    badge: { top: '#2f6be0', bottom: '#0d2a6e', edge: '#06163d', color: '#e0ecff' },
    logo: portalsLogo,
    pattern: { src: portalsPattern, size: 46, opacity: 0.2, brick: true },
  },
  MRKT: {
    rgb: '254,215,13',
    badge: { top: '#fff07a', bottom: '#f2c500', edge: '#a88600', color: '#050706' },
    bold: true,
    pattern: { src: mrktPattern, size: 44, opacity: 0.14, brick: true },
  },
  // маркет внутри самого Telegram: синий фирменный оттенок карточки. От голубого GetGems
  // отличает белый бейдж с самолётиком, узор из круглых логотипов и цена в звёздах.
  // Полоска белая (07.12.2026) — синяя сливалась с Portals
  Telegram: {
    rgb: '42,171,238',
    stripe: 'rgba(255,255,255,0.92)',
    badge: { top: '#ffffff', bottom: '#dbe7f3', edge: '#8a9bb0', color: '#1d8fd8' },
    logo: telegramLogo,
    bold: true,
    // вариант B (выбран 28.11): круглые логотипы среднего размера, наклон впечён в картинку
    pattern: { src: telegramPattern, size: 40, opacity: 0.18, brick: true },
  },
  // как их иконка (вариант A, 07.12.2026): графитовая кнопка с белым логотипом,
  // серебристая полоска — заметно темнее белой у Telegram
  Fragment: {
    rgb: '148,160,176',
    badge: { top: '#4a515c', bottom: '#1f2329', edge: '#0b0d10', color: '#ffffff' },
    logo: fragmentLogo,
    bold: true,
    pattern: { src: fragmentPattern, size: 40, opacity: 0.22, brick: true },
  },
}

export const OW_PURPLE = '#8b5cf6'
// шрифт цены: Manrope 800, крупно; копейки — DEC_STYLE (priceFx.js).
// У Best Price цена крупнее и с мягким фиолетовым свечением (04.12.2026)
export const PRICE_FONT = { fontSize: 19, fontWeight: 800, color: '#ffffff', letterSpacing: '-0.4px' }
export const BEST_PRICE_FONT = { ...PRICE_FONT, fontSize: 22, letterSpacing: '-0.5px', textShadow: '0 0 14px rgba(167,139,250,0.55)' }

export const PILL = {
  display: 'inline-flex', alignItems: 'center', gap: 4,
  fontSize: 10, fontWeight: 600,
  padding: '2px 8px',
  borderRadius: 999,
  lineHeight: '14px',
}

// Объёмная «резиновая» кнопка как на пульте: выпуклый верх с бликом,
// торец снизу (сплошная тень цвета edge) и мягкая тень под кнопкой.
export function button3d({ top, bottom, edge }) {
  return {
    background: `radial-gradient(120% 90% at 50% 0%, rgba(255,255,255,0.45) 0%, rgba(255,255,255,0) 55%), linear-gradient(180deg, ${top} 0%, ${bottom} 100%)`,
    border: 'none',
    boxShadow: [
      'inset 0 1px 0 rgba(255,255,255,0.55)',   // кромка блика
      'inset 0 -1.5px 1px rgba(0,0,0,0.22)',    // скругление низа
      `0 2px 0 ${edge}`,                        // толщина кнопки
      '0 3px 6px rgba(0,0,0,0.55)',             // тень на карточку
    ].join(', '),
    textShadow: '0 1px 0 rgba(255,255,255,0.18)',
    transform: 'translateY(-1px)',
  }
}

// Процент редкости — выпуклая кнопочка (блик сверху, торец снизу); при нажатии вдавливается.
// Один вид для карточки лота и для окна моделей (07.12.2026)
export const RARITY_RAISED = {
  transform: 'translateY(0)',
  boxShadow: '0 1.5px 0 rgba(0,0,0,0.6), 0 2px 4px rgba(0,0,0,0.35), inset 0 1px 0 rgba(255,255,255,0.14)',
}
export const RARITY_PRESSED = {
  transform: 'translateY(1px)',
  boxShadow: '0 0.5px 0 rgba(0,0,0,0.6), inset 0 1px 2px rgba(0,0,0,0.35)',
}
export const rarityChip = pct => ({
  fontWeight: 700, color: rarityColor(pct),
  padding: '1px 6px', borderRadius: 6,
  background: 'linear-gradient(180deg, rgba(255,255,255,0.15) 0%, rgba(255,255,255,0.05) 100%)',
  border: '1px solid rgba(255,255,255,0.16)',
  ...RARITY_RAISED,
})

// Номер подарка — чёрная плашка, вдавленная в карточку (25.12.2026): тень внутри сверху, свет на нижней кромке.
// Рядом выпуклая редкость — она нажимается, номер нет; и узор карточки под цифрами не мешает
export const NUMBER_CHIP = {
  flexShrink: 0, padding: '0 6px', borderRadius: 2, fontSize: 11, lineHeight: '18px', fontWeight: 700,
  fontFamily: "'JetBrains Mono', ui-monospace, monospace", letterSpacing: '-0.2px',   // как серийный номер
  color: 'rgba(255,255,255,0.74)', textShadow: '0 -1px 0 #000',
  background: 'linear-gradient(180deg, #000 0%, #0b0a10 45%, #1c1a24 100%)',
  boxShadow: [
    'inset 0 2px 3px rgba(0,0,0,0.95)',          // верхняя стенка бросает тень внутрь
    'inset 1px 0 2px rgba(0,0,0,0.7)',
    'inset 0 -1px 0 rgba(255,255,255,0.05)',     // на дно снизу попадает свет
    '0 1px 0 rgba(255,255,255,0.24)',            // нижняя кромка карточки ловит блик
    '0 -1px 0 rgba(0,0,0,0.65)',
  ].join(', '),
}

export const BEST_BG = 'linear-gradient(135deg, rgba(109,40,217,0.2) 0%, rgba(139,92,246,0.07) 100%)'
// оттенок маркета слева, растворяется к середине карточки
export const tintBg = rgb => `linear-gradient(90deg, rgba(${rgb},0.07) 0%, rgba(${rgb},0.02) 45%, rgba(255,255,255,0.025) 100%)`
