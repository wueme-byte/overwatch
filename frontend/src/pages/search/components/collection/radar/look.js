import { rarityColor } from '../../../../../lib/rarity'
import { isCrafted } from '../../../../../lib/radarLayout'

// Общий вид радара моделей: цвета и пометка «невысокий экран»
export const PURPLE = '#c4b5fd'
// Невысокий экран (старые iPhone): карточка модели и подписи компактнее — круг крупнее.
// 07.12.2026 (iPhone 7): карточка ещё на ~30% ниже, кнопки процентов в один ряд с прокруткой
export const SHORT_SCREEN = 700

// Цвет уровня крафтовых (Legendary / Epic / Rare / Uncommon) — как в Telegram, тот же, что на
// карточках лотов; у процентов обычных моделей — общий фиолетовый (радужные проценты не нужны)
export const tierColor = label => {
  const c = isCrafted(label) && rarityColor(label)
  return c && c.startsWith('#') ? c : PURPLE      // '?' (уровень неизвестен) — фиолетовый
}
// #rrggbb + прозрачность → #rrggbbaa
export const tint = (hex, a) => hex + Math.round(a * 255).toString(16).padStart(2, '0')
