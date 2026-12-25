// Надписи шторок, которые открываются в Search: Sniper (WatchSheet) и TARGET (TargetSheet) —
// EN/RU/UK, как у остальных настроек (21.12.2026). Общие надписи (маркеты, кнопки) — cfgText.js → ui.

const EN = {
  sales: {
    title: 'Sales history', lot: 'This lot', all: 'All',
    verdict: (n, of) => (n === 0 ? `None of the last ${of} sales was higher` : `${n} of the last ${of} sold for more`),
    pace: { day: n => `about ${n} a day`, week: n => `about ${n} a week`, rare: 'sells rarely' },
    typical: 'Usual price', last: 'Last sale', empty: 'No sales yet', error: 'Couldn’t load the sales', retry: 'Try again',
    period: d => `${d}d`, ago: { m: n => `${n}m`, h: n => `${n}h`, d: n => `${n}d` }, again: n => `sold ×${n}`,
  },
  sniper: {
    what: 'What you’re looking for', anyModel: 'Any model', anyBackdrop: 'any backdrop',
    when: 'When to ping you',
    cheaper: ['Cheaper than now', p => (p ? `Cheapest right now: ${p} GRAM` : 'Nothing on sale now — we’ll ping about the first one')],
    price: ['At my price', 'Your price or cheaper'],
    any: ['Every new one', 'Whatever the price'],
    cheapest: 'now',
    condUnder: p => `Under ${p} GRAM`, condPrice: p => `${p} GRAM or cheaper`, condAny: 'Every new one',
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
  sales: {
    title: 'История продаж', lot: 'Этот лот', all: 'Все',
    verdict: (n, of) => (n === 0 ? `Ни одна из последних продаж (${of}) не была дороже` : `Дороже купили ${n} из последних ${of}`),
    pace: { day: n => `около ${n} в день`, week: n => `около ${n} в неделю`, rare: 'продаётся редко' },
    typical: 'Обычная цена', last: 'Последняя', empty: 'Продаж пока нет', error: 'Продажи не загрузились', retry: 'Ещё раз',
    period: d => `${d}д`, ago: { m: n => `${n} мин`, h: n => `${n} ч`, d: n => `${n} д` }, again: n => `продан ×${n}`,
  },
  sniper: {
    what: 'Что ищем', anyModel: 'Любая модель', anyBackdrop: 'любой фон',
    when: 'Когда написать',
    cheaper: ['Дешевле, чем сейчас', p => (p ? `Самый дешёвый сейчас: ${p} GRAM` : 'Сейчас ничего не продаётся — напишем о первом')],
    price: ['По моей цене', 'По вашей цене или дешевле'],
    any: ['О каждом новом', 'По любой цене'],
    cheapest: 'сейчас',
    condUnder: p => `Дешевле ${p} GRAM`, condPrice: p => `${p} GRAM или дешевле`, condAny: 'Каждый новый',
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
  sales: {
    title: 'Історія продажів', lot: 'Цей лот', all: 'Усі',
    verdict: (n, of) => (n === 0 ? `Жоден з останніх продажів (${of}) не був дорожчим` : `Дорожче купили ${n} з останніх ${of}`),
    pace: { day: n => `близько ${n} на день`, week: n => `близько ${n} на тиждень`, rare: 'продається рідко' },
    typical: 'Звична ціна', last: 'Останній', empty: 'Продажів поки немає', error: 'Продажі не завантажились', retry: 'Ще раз',
    period: d => `${d}д`, ago: { m: n => `${n} хв`, h: n => `${n} год`, d: n => `${n} д` }, again: n => `продано ×${n}`,
  },
  sniper: {
    what: 'Що шукаємо', anyModel: 'Будь-яка модель', anyBackdrop: 'будь-який фон',
    when: 'Коли написати',
    cheaper: ['Дешевше, ніж зараз', p => (p ? `Найдешевший зараз: ${p} GRAM` : 'Зараз нічого не продається — напишемо про перший')],
    price: ['За моєю ціною', 'За вашою ціною або дешевше'],
    any: ['Про кожен новий', 'За будь-якою ціною'],
    cheapest: 'зараз',
    condUnder: p => `Дешевше за ${p} GRAM`, condPrice: p => `${p} GRAM або дешевше`, condAny: 'Кожен новий',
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
