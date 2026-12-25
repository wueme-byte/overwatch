// Вибрация Number Sniper (25.12.2026). Звуков нет — решение владельца.
const haptic = () => window.Telegram?.WebApp?.HapticFeedback
const bump = force => haptic()?.impactOccurred?.(force)
const GAP_MS = 90
let last = 0

export const feel = {
  near(left) {                                         // цель близко: чем ближе, тем сильнее
    const t = performance.now()
    if (t - last < GAP_MS) return
    last = t
    bump(left > 6 ? 'light' : left > 2 ? 'medium' : 'heavy')
  },
  shot() { bump('heavy') },
  end(hit) { haptic()?.notificationOccurred?.(hit ? 'success' : 'error') },
}
