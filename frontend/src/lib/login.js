// Подпись «логин://EQUIPMENT» в шапках и «логин@overwatch» в терминалах (26.12.2026, просьба владельца; раньше OW://).
// Имя из Telegram, только для вида; нет логина — латинские буквы имени, нет и их — ow.
const LONG = 16

export function loginOf(user = window.Telegram?.WebApp?.initDataUnsafe?.user) {
  const name = user?.username || (user?.first_name || '').replace(/[^A-Za-z0-9_]/g, '')
  return name ? name.slice(0, LONG).toLowerCase() : 'ow'
}
