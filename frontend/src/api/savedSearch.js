// Сохранённый поиск (11.12.2026): человек закрыл Overwatch и открыл снова — коллекция,
// выбранные модели и фоны на месте, выбирать заново не надо.
//
// Где хранится: облако Telegram (WebApp.CloudStorage — своё у каждого пользователя,
// одно на все его устройства, наш сервер не участвует) + копия в localStorage, чтобы
// экран открывался сразу. При запуске (main.jsx) облачная копия, если она новее,
// переписывается в localStorage — так выбор переезжает на другое устройство.
//
// Формат: { t: время, last: имя открытой коллекции или null,
//           f: { 'Myth Masks': { m: [модели], b: [фоны], t } } }

const KEY = 'ow_search'
const MAX_COLLECTIONS = 20   // помним фильтры стольких последних коллекций
const CLOUD_MAX = 4000       // предел значения в CloudStorage — 4096 символов

const cloud = () => {
  const tg = window.Telegram?.WebApp
  try { return tg?.isVersionAtLeast?.('6.9') ? tg.CloudStorage : null } catch { return null }
}

function read() {
  try {
    const s = JSON.parse(localStorage.getItem(KEY))
    if (s && typeof s === 'object' && s.f && typeof s.f === 'object') return s
  } catch { /* битое или недоступно */ }
  return { t: 0, last: null, f: {} }
}

function write(state) {
  state.t = Date.now()
  // старые коллекции уходят первыми, пока не влезет в лимиты
  const names = Object.keys(state.f).sort((a, b) => (state.f[b].t || 0) - (state.f[a].t || 0))
  for (const n of names.slice(MAX_COLLECTIONS)) delete state.f[n]
  let text = JSON.stringify(state)
  for (let i = Math.min(names.length, MAX_COLLECTIONS) - 1; text.length > CLOUD_MAX && i >= 0; i--) {
    if (names[i] === state.last) continue
    delete state.f[names[i]]
    text = JSON.stringify(state)
  }
  try { localStorage.setItem(KEY, text) } catch { /* приватный режим */ }
  try { cloud()?.setItem(KEY, text) } catch { /* старый Telegram */ }
}

/** При запуске: облачная копия новее — берём её (выбор с другого устройства). */
export function syncFromCloud() {
  try {
    cloud()?.getItem(KEY, (err, text) => {
      if (err || !text) return
      try {
        const remote = JSON.parse(text)
        if (remote?.f && (remote.t || 0) > read().t) localStorage.setItem(KEY, text)
      } catch { /* битое — оставляем своё */ }
    })
  } catch { /* старый Telegram */ }
}

/** Фильтры коллекции: { models: [...], backdrops: [...] } (пустые — «все»). */
export function getFilters(name) {
  const e = read().f[name]
  return {
    models: Array.isArray(e?.m) ? e.m : [],
    backdrops: Array.isArray(e?.b) ? e.b : [],
  }
}

export function saveFilters(name, models, backdrops) {
  const s = read()
  const prev = s.f[name]
  if (!models.length && !backdrops.length) {
    if (!prev) return
    delete s.f[name]
  } else {
    if (prev && same(prev.m, models) && same(prev.b, backdrops)) return
    s.f[name] = { m: models, b: backdrops, t: Date.now() }
  }
  write(s)
}

/** Коллекция, открытая в момент закрытия приложения (null — человек вышел к списку). */
export const getLast = () => read().last

export function setLast(name) {
  const s = read()
  if (s.last === name) return
  s.last = name
  write(s)
}

const same = (a = [], b = []) => a.length === b.length && a.every((x, i) => x === b[i])
