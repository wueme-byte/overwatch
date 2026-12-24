// Системная кнопка «Назад» Telegram (24.12.2026): на Android это и кнопка телефона. Каждый экран,
// лист и окошко сами говорят, как их закрыть (hooks/useBackButton.js); нажали — закрывается верхнее.
// Пусто (главная) — кнопки нет, работает обычное «Закрыть».

// что выше: лист лежит на экране, окошко — на листе. На одном уровне выше тот, кто открылся позже
export const SCREEN = 0, INNER = 1, SHEET = 2, POPUP = 3
const DOUBLE_TAP = 400      // мс: экран уходит с анимацией ~300 мс, второе нажатие не должно закрыть лишнее

export class BackStack {
  constructor(onChange, now = () => Date.now()) {
    this.items = []; this.onChange = onChange; this.now = now; this.last = -Infinity
  }

  add(close, level) {
    const item = { close, level }
    const above = this.items.findIndex(x => x.level > level)
    this.items.splice(above < 0 ? this.items.length : above, 0, item)
    this.onChange(true)
    return () => {
      this.items = this.items.filter(x => x !== item)
      this.onChange(this.items.length > 0)
    }
  }

  press() {
    if (this.now() - this.last < DOUBLE_TAP) return
    this.last = this.now()
    this.items.at(-1)?.close()
  }
}

const button = () => {
  const tg = window.Telegram?.WebApp
  try { return tg?.isVersionAtLeast?.('6.1') ? tg.BackButton : null } catch { return null }
}

let wired = false
export const backStack = new BackStack(open => {
  const b = button()
  if (!b) return
  if (!wired) { wired = true; b.onClick(() => backStack.press()) }
  if (open) b.show()
  else b.hide()
})
