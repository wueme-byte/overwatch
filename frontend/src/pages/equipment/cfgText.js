// Надписи настройки инструмента (ToolConfig) на английском, русском и украинском
// (21.12.2026, владелец: «при настройке каждого инструмента — только рус и укр»).
// Поле — вопрос простыми словами; подсказка с примером видна всегда (раньше пряталась за «i»)
// и меняется под выбранное значение: pc('20%') → 0.2, ex(12.4, -0.2) → 9.9.

export const CFG_LANGS = ['en', 'ru', 'uk']
export const CFG_FLAGS = { en: '🇬🇧', ru: '🇷🇺', uk: '🇺🇦' }

const pc = v => (parseFloat(String(v).replace(',', '.')) || 0) / 100
const ex = (base, k) => Number((base * (1 + k)).toFixed(1))
const num = v => parseFloat(String(v).replace(',', '.'))

const EN = {
  ui: {
    setup: 'SETUP', edit: 'EDIT', start: 'Start watching', save: 'Save', saving: 'Saving…', del: 'Delete this watch',
    foot: 'Checks every 30 s · the bot pings you in Telegram', full: 'You already have 5 overwatches — remove one first',
    failed: 'Something went wrong', marketsAll: n => `All ${n} markets`, change: 'CHANGE ›', done: 'DONE',
    pickCollection: 'Pick a collection', nothing: 'Nothing found', collectionsFailed: 'Couldn’t load collections — close and open this again',
    allBackdrops: 'Any backdrop', choose: 'Choose ›', findBackdrop: 'Find a backdrop', ready: 'Done',
    allModels: 'Any model', models: n => `${n} models`, pickFirst: 'Pick a collection first', modelsFailed: 'Couldn’t load models — retry', modelsLoading: 'Loading models…',
    rarePick: 'Pick a collection — we find its rarest models.', rareLoading: 'Loading the models…', rareFailed: 'Couldn’t load this collection’s models.',
    retry: 'Try again', rareNone: 'No models rarer than 3% in this collection.', rareAuto: 'We pick them for you — nothing to set',
    modelCount: n => `${n} model${n === 1 ? '' : 's'}`,
  },
  collection: 'Collection',
  markets: 'Markets',
  model: {
    by: { label: 'Compare the price with', labels: { model: 'Same model', backdrop: 'Same backdrop' } },
    backdrops: { label: 'Which backdrops', hint: v => (v.length ? 'Any model' : 'None picked — any backdrop') },
    models: { label: 'Which models', hint: 'None picked — any model' },
    under: { label: 'How much cheaper than the rest', hint: (v, all) => (all.by === 'backdrop' ? `Others on this backdrop from 12.4 → you get ${ex(12.4, -pc(v))} or less` : `Others from 12.4 → you get ${ex(12.4, -pc(v))} or less`) },
  },
  arb: {
    gap: { label: 'Profit at least', labels: { '5%': '+5%', '8%': '+8%', '12%': '+12%' }, hint: v => `Buy for 10 → resells for ${ex(10, pc(v))}+ after fees` },
    minPrice: {
      label: 'Skip cheap gifts', labels: { Any: 'Don’t skip', '5 TON': 'under 5 GRAM', '20 TON': 'under 20 GRAM' },
      hint: v => (v === 'Any' ? '+8% of 1 GRAM is pennies — skip them for bigger wins' : `Only gifts from ${num(v)} GRAM — +8% is ${(num(v) * 0.08).toFixed(1)} GRAM or more`),
    },
    markets: 'Buy on',
  },
  rares: {
    rarest: { label: 'It catches the rarest models' },
    over: { label: 'Pay up to: cheapest +', labels: { '20%': '20%', '40%': '40%', '60%': '60%' }, hint: v => `Cheapest is 42 → rares up to ${ex(42, pc(v))} GRAM` },
  },
  black: {
    backdrops: { label: 'Backdrops' },
    under: { label: 'How much cheaper than other blacks', hint: v => `Other Onyx Black from 33 → you get ${ex(33, -pc(v))} or less` },
  },
  dip: {
    drop: { label: 'Cheapest price falls by', labels: { '5%': '−5%', '10%': '−10%', '20%': '−20%' }, hint: v => `Cheapest 7.8 → ${ex(7.8, -pc(v))}` },
    window: { label: 'Within' },
  },
  numbers: {
    patterns: {
      label: 'Which numbers', labels: { '#1–#100': '#1 – #100', '777-style': '777 · 1111', 'Round 1000s': '1000 · 5000', 'Mirror 1221': '1221 · 70007', 'Double 301301': '301301 · 218218' },
      hint: '1221 · 70007 — same both ways. 301301 — two equal halves.',
    },
    maxPrice: { label: 'Pay up to', hint: v => (num(v) > 0 ? `#61 for ${num(v)} GRAM or less pings you; pricier — no` : 'E.g. 80 GRAM → #61 for 68 pings you, for 95 it doesn’t') },
  },
}

// русский и украинский: падежи после числа (1 модель, 2 модели, 5 моделей)
const plural = (n, [one, few, many]) => {
  const d = n % 10, h = n % 100
  if (d === 1 && h !== 11) return one
  return d >= 2 && d <= 4 && (h < 12 || h > 14) ? few : many
}

const RU = {
  ui: {
    setup: 'НАСТРОЙКА', edit: 'ПРАВКА', start: 'Начать слежку', save: 'Сохранить', saving: 'Сохраняю…', del: 'Удалить эту слежку',
    foot: 'Проверка каждые 30 с · бот напишет в Telegram', full: 'У вас уже 5 слежек — сначала удалите одну',
    failed: 'Что-то пошло не так', marketsAll: n => `Все ${n} маркетов`, change: 'ИЗМЕНИТЬ ›', done: 'ГОТОВО',
    pickCollection: 'Выберите коллекцию', nothing: 'Ничего не найдено', collectionsFailed: 'Не загрузились коллекции — закройте и откройте снова',
    allBackdrops: 'Любой фон', choose: 'Выбрать ›', findBackdrop: 'Найти фон', ready: 'Готово',
    allModels: 'Любая модель', models: n => `${n} ${plural(n, ['модель', 'модели', 'моделей'])}`, pickFirst: 'Сначала выберите коллекцию', modelsFailed: 'Модели не загрузились — ещё раз', modelsLoading: 'Загружаю модели…',
    rarePick: 'Выберите коллекцию — найдём самые редкие модели.', rareLoading: 'Загружаю модели…', rareFailed: 'Не загрузились модели коллекции.',
    retry: 'Ещё раз', rareNone: 'В коллекции нет моделей реже 3%.', rareAuto: 'Выбираем сами — настраивать не нужно',
    modelCount: n => `${n} ${plural(n, ['модель', 'модели', 'моделей'])}`,
  },
  collection: 'Коллекция',
  markets: 'Маркеты',
  model: {
    by: { label: 'С чем сравнивать цену', labels: { model: 'Такая же модель', backdrop: 'Такой же фон' } },
    backdrops: { label: 'Какие фоны', hint: v => (v.length ? 'Модель любая' : 'Ничего не выбрано — любой фон') },
    models: { label: 'Какие модели', hint: 'Ничего не выбрано — любая модель' },
    under: { label: 'Насколько дешевле остальных', hint: (v, all) => (all.by === 'backdrop' ? `Остальные на этом фоне от 12.4 → придёт ${ex(12.4, -pc(v))} или дешевле` : `Остальные от 12.4 → придёт ${ex(12.4, -pc(v))} или дешевле`) },
  },
  arb: {
    gap: { label: 'Прибыль не меньше', labels: EN.arb.gap.labels, hint: v => `Купил за 10 → продашь за ${ex(10, pc(v))}+ после комиссий` },
    minPrice: {
      label: 'Пропускать дешёвые', labels: { Any: 'Не пропускать', '5 TON': 'дешевле 5 GRAM', '20 TON': 'дешевле 20 GRAM' },
      hint: v => (v === 'Any' ? '+8% от 1 GRAM — копейки. Пропустите мелочь ради крупных' : `Только от ${num(v)} GRAM — +8% это ${(num(v) * 0.08).toFixed(1)} GRAM и больше`),
    },
    markets: 'Где покупать',
  },
  rares: {
    rarest: { label: 'Ловит самые редкие модели' },
    over: { label: 'Платить до: самый дешёвый +', labels: EN.rares.over.labels, hint: v => `Самый дешёвый 42 → редкие до ${ex(42, pc(v))} GRAM` },
  },
  black: {
    backdrops: { label: 'Фоны' },
    under: { label: 'Насколько дешевле других чёрных', hint: v => `Другие Onyx Black от 33 → придёт ${ex(33, -pc(v))} или дешевле` },
  },
  dip: {
    drop: { label: 'Самая низкая цена падает на', labels: EN.dip.drop.labels, hint: v => `Самая низкая 7.8 → ${ex(7.8, -pc(v))}` },
    window: { label: 'За', labels: { '15 min': '15 мин', '1 hour': '1 час', '24 hours': '24 часа' } },
  },
  numbers: {
    patterns: { label: 'Какие номера', labels: EN.numbers.patterns.labels, hint: '1221 · 70007 — одинаково с обеих сторон. 301301 — две равные половины.' },
    maxPrice: { label: 'Платить до', hint: v => (num(v) > 0 ? `#61 за ${num(v)} GRAM или дешевле — напишем; дороже — нет` : 'Например 80 GRAM → #61 за 68 — напишем, за 95 — нет') },
  },
}

const UK = {
  ui: {
    setup: 'НАЛАШТУВАННЯ', edit: 'РЕДАГУВАННЯ', start: 'Почати стеження', save: 'Зберегти', saving: 'Зберігаю…', del: 'Видалити це стеження',
    foot: 'Перевірка кожні 30 с · бот напише в Telegram', full: 'У вас уже 5 стежень — спершу видаліть одне',
    failed: 'Щось пішло не так', marketsAll: n => `Усі ${n} маркетів`, change: 'ЗМІНИТИ ›', done: 'ГОТОВО',
    pickCollection: 'Оберіть колекцію', nothing: 'Нічого не знайдено', collectionsFailed: 'Колекції не завантажились — закрийте й відкрийте знову',
    allBackdrops: 'Будь-який фон', choose: 'Вибрати ›', findBackdrop: 'Знайти фон', ready: 'Готово',
    allModels: 'Будь-яка модель', models: n => `${n} ${plural(n, ['модель', 'моделі', 'моделей'])}`, pickFirst: 'Спершу оберіть колекцію', modelsFailed: 'Моделі не завантажились — ще раз', modelsLoading: 'Завантажую моделі…',
    rarePick: 'Оберіть колекцію — знайдемо найрідкісніші моделі.', rareLoading: 'Завантажую моделі…', rareFailed: 'Моделі колекції не завантажились.',
    retry: 'Ще раз', rareNone: 'У колекції немає моделей, рідших за 3%.', rareAuto: 'Обираємо самі — налаштовувати не треба',
    modelCount: n => `${n} ${plural(n, ['модель', 'моделі', 'моделей'])}`,
  },
  collection: 'Колекція',
  markets: 'Маркети',
  model: {
    by: { label: 'З чим порівнювати ціну', labels: { model: 'Така сама модель', backdrop: 'Такий самий фон' } },
    backdrops: { label: 'Які фони', hint: v => (v.length ? 'Модель будь-яка' : 'Нічого не вибрано — будь-який фон') },
    models: { label: 'Які моделі', hint: 'Нічого не вибрано — будь-яка модель' },
    under: { label: 'Наскільки дешевше за інші', hint: (v, all) => (all.by === 'backdrop' ? `Інші на цьому фоні від 12.4 → прийде ${ex(12.4, -pc(v))} або дешевше` : `Інші від 12.4 → прийде ${ex(12.4, -pc(v))} або дешевше`) },
  },
  arb: {
    gap: { label: 'Прибуток не менше', labels: EN.arb.gap.labels, hint: v => `Купив за 10 → продаси за ${ex(10, pc(v))}+ після комісій` },
    minPrice: {
      label: 'Пропускати дешеві', labels: { Any: 'Не пропускати', '5 TON': 'дешевше 5 GRAM', '20 TON': 'дешевше 20 GRAM' },
      hint: v => (v === 'Any' ? '+8% від 1 GRAM — копійки. Пропустіть дрібницю заради великих' : `Тільки від ${num(v)} GRAM — +8% це ${(num(v) * 0.08).toFixed(1)} GRAM і більше`),
    },
    markets: 'Де купувати',
  },
  rares: {
    rarest: { label: 'Ловить найрідкісніші моделі' },
    over: { label: 'Платити до: найдешевший +', labels: EN.rares.over.labels, hint: v => `Найдешевший 42 → рідкісні до ${ex(42, pc(v))} GRAM` },
  },
  black: {
    backdrops: { label: 'Фони' },
    under: { label: 'Наскільки дешевше за інші чорні', hint: v => `Інші Onyx Black від 33 → прийде ${ex(33, -pc(v))} або дешевше` },
  },
  dip: {
    drop: { label: 'Найнижча ціна падає на', labels: EN.dip.drop.labels, hint: v => `Найнижча 7.8 → ${ex(7.8, -pc(v))}` },
    window: { label: 'За', labels: { '15 min': '15 хв', '1 hour': '1 година', '24 hours': '24 години' } },
  },
  numbers: {
    patterns: { label: 'Які номери', labels: EN.numbers.patterns.labels, hint: '1221 · 70007 — однаково з обох боків. 301301 — дві рівні половини.' },
    maxPrice: { label: 'Платити до', hint: v => (num(v) > 0 ? `#61 за ${num(v)} GRAM або дешевше — напишемо; дорожче — ні` : 'Наприклад 80 GRAM → #61 за 68 — напишемо, за 95 — ні') },
  },
}

const ALL = { en: EN, ru: RU, uk: UK }

/** Надписи настройки на языке lang: ui — общие, field(tool, key) — поле инструмента. */
export function cfgText(lang) {
  const L = ALL[lang] || EN
  return {
    ui: L.ui,
    field(tool, key) {
      if (key === 'collection') return { label: L.collection }
      if (key === 'markets') return { label: L[tool]?.markets || L.markets }
      return L[tool]?.[key] || EN[tool]?.[key] || { label: key }
    },
  }
}

/** Язык настройки: тот же, что у карточки, если он есть среди EN/RU/UK, иначе английский. */
export const cfgLangOf = lang => (CFG_LANGS.includes(lang) ? lang : 'en')
