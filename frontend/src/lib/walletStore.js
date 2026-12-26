// Память TON Connect — своя у каждого аккаунта Telegram (26.12.2026). На одном телефоне localStorage общий
// на все аккаунты: кошелёк, подключённый с одного, сам появлялся у другого.
const OLD = 'ton-connect'            // так SDK называл ключи, пока память была общей

export function walletStore(userId) {
  const own = `ow:ton:${userId || 'web'}:`
  try {                              // чей был общий сеанс, не узнать — убираем, кошелёк подключат ещё раз
    Object.keys(localStorage).filter(k => k.startsWith(OLD)).forEach(k => localStorage.removeItem(k))
  } catch { /* приватный режим */ }
  const memory = new Map()           // localStorage закрыт — помним, пока открыто приложение
  return {
    async getItem(k) {
      try { return localStorage.getItem(own + k) ?? memory.get(k) ?? null } catch { return memory.get(k) ?? null }
    },
    async setItem(k, v) {
      try { localStorage.setItem(own + k, v) } catch { memory.set(k, v) }
    },
    async removeItem(k) {
      memory.delete(k)
      try { localStorage.removeItem(own + k) } catch { /* приватный режим */ }
    },
  }
}
