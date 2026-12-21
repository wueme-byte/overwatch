// Надписи шторок, которые открываются в Search: Sniper (WatchSheet) и TARGET (TargetSheet) —
// EN/RU/UK, как у остальных настроек (21.12.2026). Общие надписи (маркеты, кнопки) — cfgText.js → ui.

const EN = {
  sniper: {
    what: 'What you’re looking for', anyModel: 'Any model', anyBackdrop: 'any backdrop',
    when: 'When to ping you',
    cheaper: ['Cheaper than now', p => (p ? `Cheapest right now: ${p} TON` : 'Nothing on sale now — we’ll ping about the first one')],
    price: ['At my price', 'Your price or cheaper'],
    any: ['Every new one', 'Whatever the price'],
    cheapest: 'now',
    condUnder: p => `Under ${p} TON`, condPrice: p => `${p} TON or cheaper`, condAny: 'Every new one',
    pause: 'Pause', resume: 'Resume', stop: 'Delete this watch', all: 'All my watches ›',
    foot: (n, max) => `Checks every 30 s · ${n} of ${max} watches used`,
    bar: 'We’ll ping you when the right gift appears', watching: 'Watching', paused: 'Paused', edit: 'EDIT',
  },
  target: {
    now: 'NOW', when: 'What to ping you about',
    drop: ['Price goes down', 'Any cut'], rise: ['Price goes up', 'The seller wants more'],
    move: ['Moves to another market', 'Where and for how much'], gone: ['Sold or taken off sale', 'We keep watching in case it’s back'],
    back: ['Back on sale', 'With the new price'],
    under: 'only below', lock: 'LOCK TARGET', locking: 'Locking…',
    foot: (n, max) => `Checks every 2 min or so · ${n} of ${max} watches used`,
  },
  muted: 'The bot can’t message you — allow messages in its chat',
  full: max => `You already have ${max} watches — remove one in Equipment`,
}

const RU = {
  sniper: {
    what: 'Что ищем', anyModel: 'Любая модель', anyBackdrop: 'любой фон',
    when: 'Когда написать',
    cheaper: ['Дешевле, чем сейчас', p => (p ? `Самый дешёвый сейчас: ${p} TON` : 'Сейчас ничего не продаётся — напишем о первом')],
    price: ['По моей цене', 'По вашей цене или дешевле'],
    any: ['О каждом новом', 'По любой цене'],
    cheapest: 'сейчас',
    condUnder: p => `Дешевле ${p} TON`, condPrice: p => `${p} TON или дешевле`, condAny: 'Каждый новый',
    pause: 'Пауза', resume: 'Продолжить', stop: 'Удалить эту слежку', all: 'Все мои слежки ›',
    foot: (n, max) => `Проверка каждые 30 с · занято слежек: ${n} из ${max}`,
    bar: 'Напишем, когда появится нужный подарок', watching: 'Слежу', paused: 'На паузе', edit: 'ПРАВКА',
  },
  target: {
    now: 'СЕЙЧАС', when: 'О чём написать',
    drop: ['Цена снизилась', 'Любое снижение'], rise: ['Цена выросла', 'Продавец хочет больше'],
    move: ['Другой маркет', 'Куда переехал и за сколько'], gone: ['Продан или снят с продажи', 'Следим дальше — вдруг вернётся'],
    back: ['Снова в продаже', 'И по какой цене'],
    under: 'только ниже', lock: 'ВЗЯТЬ В ЦЕЛЬ', locking: 'Беру в цель…',
    foot: (n, max) => `Проверка примерно каждые 2 мин · занято слежек: ${n} из ${max}`,
  },
  muted: 'Бот не может вам написать — разрешите сообщения в его чате',
  full: max => `Все места заняты (${max}) — удалите одну слежку в Equipment`,
}

const UK = {
  sniper: {
    what: 'Що шукаємо', anyModel: 'Будь-яка модель', anyBackdrop: 'будь-який фон',
    when: 'Коли написати',
    cheaper: ['Дешевше, ніж зараз', p => (p ? `Найдешевший зараз: ${p} TON` : 'Зараз нічого не продається — напишемо про перший')],
    price: ['За моєю ціною', 'За вашою ціною або дешевше'],
    any: ['Про кожен новий', 'За будь-якою ціною'],
    cheapest: 'зараз',
    condUnder: p => `Дешевше за ${p} TON`, condPrice: p => `${p} TON або дешевше`, condAny: 'Кожен новий',
    pause: 'Пауза', resume: 'Продовжити', stop: 'Видалити це стеження', all: 'Усі мої стеження ›',
    foot: (n, max) => `Перевірка кожні 30 с · зайнято місць: ${n} з ${max}`,
    bar: 'Напишемо, коли з’явиться потрібний подарунок', watching: 'Стежу', paused: 'На паузі', edit: 'ЗМІНИТИ',
  },
  target: {
    now: 'ЗАРАЗ', when: 'Про що написати',
    drop: ['Ціна знизилась', 'Будь-яке зниження'], rise: ['Ціна зросла', 'Продавець хоче більше'],
    move: ['Інший маркет', 'Куди переїхав і за скільки'], gone: ['Продано або знято з продажу', 'Стежимо далі — раптом повернеться'],
    back: ['Знову в продажу', 'І за якою ціною'],
    under: 'лише нижче', lock: 'ВЗЯТИ В ЦІЛЬ', locking: 'Беру в ціль…',
    foot: (n, max) => `Перевірка приблизно кожні 2 хв · зайнято місць: ${n} з ${max}`,
  },
  muted: 'Бот не може вам написати — дозвольте повідомлення в його чаті',
  full: max => `Усі місця зайняті (${max}) — видаліть одне стеження в Equipment`,
}

const ALL = { en: EN, ru: RU, uk: UK }
export const searchText = lang => ALL[lang] || EN

const fmt = n => String(Math.round(n * 100) / 100)

/** Условие слежки Sniper словами; tx — searchText(lang).sniper */
export function conditionText(w, tx) {
  if (w.mode === 'cheaper' && w.price) return tx.condUnder(fmt(w.price))
  if (w.mode === 'price') return tx.condPrice(fmt(w.price))
  return tx.condAny
}
