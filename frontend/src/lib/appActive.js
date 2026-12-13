// Активно ли приложение (13.12.2026, п.4 списка улучшений): свёрнуто в плашку Telegram
// (событие deactivated, Bot API 8.0+) или вкладка скрыта — анимации стоят (класс ow-paused
// на <html>, index.css) и опросы сервера пропускают ход (isAppActive). Вернулось — всё идёт дальше.

let telegramActive = true

const update = () => {
  document.documentElement.classList.toggle('ow-paused', !isAppActive())
}

export function isAppActive() {
  return telegramActive && !document.hidden
}

export function watchAppActive() {
  document.addEventListener('visibilitychange', update)
  const tg = window.Telegram?.WebApp
  try {
    tg?.onEvent?.('activated', () => { telegramActive = true; update() })
    tg?.onEvent?.('deactivated', () => { telegramActive = false; update() })
  } catch { /* старый Telegram без этих событий — остаётся только visibilitychange */ }
  update()
}
