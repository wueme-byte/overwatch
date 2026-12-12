// Что показать о каждом инструменте при выборе (ToolPicker) и какие у него настройки (ToolConfig).
// 11.12.2026, макет «+ Добавить инструмент» (смесь A и B).
//   about   — что делает, одной фразой
//   steps   — как работает, 3 шага
//   example — пример срабатывания (как придёт в боте)
//   config  — поля настройки: collection (выбор одной коллекции),
//             chips (одно из), multi (несколько из), price (своя цена в TON)
//   search  — настраивается в Search («Overwatch this search»), шторки нет
//   server  — у инструмента есть наблюдатель на сервере (12.12: Model floor, Black hunter,
//             Rares, Numbers, Floor break, Arbitrage — комиссии маркетов в watch_match.SELL_NET):
//             Deploy создаёт настоящую слежку; у остальных настройки пока только в телефоне
// Серверной части пока нет ни у кого, кроме Sniper (это и есть «Overwatch this search»):
// остальные сохраняют настройки и включаются, когда для них появится наблюдатель.

const MARKETS = ['GetGems', 'MRKT', 'Portals', 'Fragment', 'Telegram']
const markets = { key: 'markets', label: 'Markets', type: 'multi', options: MARKETS, value: MARKETS }

export const TOOL_INFO = {
  sniper: {
    about: 'Pings you the moment a lot you want shows up at your price — your saved search, watched 24/7.',
    steps: ['Pick a collection, models and backdrops in Search', 'Tap “Overwatch this search” and set your price', 'The bot pings you with Open lot · Pause · Stop'],
    example: ['Myth Mask #52871 · Pink Crush', '11.60 TON · your price 12.00'],
    search: true,
  },
  model: {
    about: 'Pings you when a gift is listed cheaper than the floor of its own model — usually a seller’s mistake or a rush sale.',
    steps: ['We keep the floor of every model, every 15 min', 'A lot is listed under its model floor by your %', 'The bot pings you with Open lot · Pause · Stop'],
    example: ['Myth Mask #52871 · Pink Crush', '11.40 TON · model floor 12.40 (−8%)'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'under', label: 'Cheaper than model floor by', type: 'chips', options: ['5%', '8%', '12%'], value: '8%' },
      { key: 'minLots', label: 'Only models with', type: 'chips', options: ['3+ lots on sale', 'Any'], value: '3+ lots on sale' },
      markets,
    ],
  },
  arb: {
    about: 'Pings you when a gift is cheaper on one market than on every other, even after fees — buy here, list there.',
    steps: ['We see all 5 markets at once', 'A lot is under the floor of every other market, after fees', 'The bot shows both prices and the gap'],
    example: ['Toy Bear #4410 · 9.20 on MRKT', 'floor on Portals 10.40 · +11% after fees'],
    server: true,
    // одна коллекция на слежку: «все коллекции» съели бы лимит GetGems (12.12)
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'gap', label: 'Gap after fees at least', type: 'chips', options: ['5%', '8%', '12%'], value: '8%' },
      { key: 'minPrice', label: 'Lot price from', type: 'chips', options: ['Any', '5 TON', '20 TON'], value: 'Any' },
      { ...markets, label: 'Buy on' },
    ],
  },
  rares: {
    about: 'Pings you when a rare model shows up close to the collection floor.',
    steps: ['We know how rare every model is', 'A rare model is listed near the floor', 'The bot pings with its rarity and price'],
    example: ['Myth Mask #9001 · Dark Knight 0.1%', '13.10 TON · floor 11.99 (+9%)'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'rarity', label: 'Rarity', type: 'chips', options: ['≤ 0.5%', '≤ 1%', '≤ 2%', 'Crafted'], value: '≤ 1%' },
      { key: 'over', label: 'Not pricier than floor by', type: 'chips', options: ['10%', '30%', '50%'], value: '30%' },
      markets,
    ],
  },
  black: {
    about: 'Pings you when a gift on a Black or Onyx Black backdrop is sold at a regular price.',
    steps: ['We track the floor of every backdrop', 'A black-backdrop lot is close to the regular floor', 'The bot pings before anyone notices'],
    example: ['Plush Pepe #1204 · Onyx Black', '41.0 TON · floor 38.5 (+6%)'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'backdrops', label: 'Backdrops', type: 'multi', options: ['Black', 'Onyx Black'], value: ['Black', 'Onyx Black'] },
      { key: 'over', label: 'Not pricier than floor by', type: 'chips', options: ['10%', '20%', '30%'], value: '20%' },
      markets,
    ],
  },
  dip: {
    about: 'Pings you when a collection floor drops fast — someone is dumping, buy the dip.',
    steps: ['We watch every collection floor', 'It drops by your % within your window', 'The bot pings with the new floor'],
    example: ['Vice Creams floor 7.90 → 6.95', '−12% in the last hour'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'drop', label: 'Floor drops by', type: 'chips', options: ['5%', '10%', '20%'], value: '10%' },
      { key: 'window', label: 'Within', type: 'chips', options: ['15 min', '1 hour', '24 hours'], value: '1 hour' },
    ],
  },
  numbers: {
    about: 'Pings you when a gift with a special number is listed — #1, #777, #1000 and the like.',
    steps: ['You pick the number patterns', 'A lot with that number shows up', 'The bot pings with its number and price'],
    example: ['Bonded Ring #777', '24.0 TON · floor 21.5'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'patterns', label: 'Numbers', type: 'multi', options: ['#1–#100', '777-style', 'Round 1000s', 'Mirror 1221'], value: ['#1–#100', '777-style'] },
      { key: 'maxPrice', label: 'At most', type: 'price' },
    ],
  },
}

// ── Языки карточки инструмента (флажки справа вверху, 11.12.2026) ────────────────────
// Переведены описание, шаги и надписи на кнопках; названия инструментов и пример
// срабатывания (номер, цена) — как есть. Арабский и персидский — справа налево (rtl).
export const LANGS = [
  { id: 'en', flag: '🇬🇧', name: 'English' },
  { id: 'ru', flag: '🇷🇺', name: 'Русский' },
  { id: 'zh', flag: '🇨🇳', name: '中文' },
  { id: 'tr', flag: '🇹🇷', name: 'Türkçe' },
  { id: 'ar', flag: '🇸🇦', name: 'العربية', rtl: true },
  { id: 'fa', flag: '🇮🇷', name: 'فارسی', rtl: true },
]

export const UI = {
  en: { configure: 'Configure', change: 'Change settings', search: 'Set up in Search ›', off: 'Turn off', eg: 'e.g.' },
  ru: { configure: 'Настроить', change: 'Изменить настройки', search: 'Настроить в Search ›', off: 'Выключить', eg: 'например' },
  zh: { configure: '配置', change: '修改设置', search: '在 Search 中设置 ›', off: '关闭', eg: '例如' },
  tr: { configure: 'Ayarla', change: 'Ayarları değiştir', search: 'Search’te ayarla ›', off: 'Kapat', eg: 'örn.' },
  ar: { configure: 'إعداد', change: 'تغيير الإعدادات', search: 'الإعداد في Search ›', off: 'إيقاف', eg: 'مثال' },
  fa: { configure: 'تنظیم', change: 'تغییر تنظیمات', search: 'تنظیم در Search ›', off: 'خاموش کردن', eg: 'مثلاً' },
}

const TR_TEXT = {
  ru: {
    sniper: ['Пишет вам, как только появляется нужный лот по вашей цене — ваш сохранённый поиск под присмотром 24/7.',
      ['Выберите коллекцию, модели и фоны в Search', 'Нажмите «Overwatch this search» и задайте цену', 'Бот пришлёт сообщение с кнопками Open lot · Pause · Stop']],
    model: ['Пишет, когда подарок выставлен дешевле флора своей модели — обычно это ошибка продавца или срочная продажа.',
      ['Мы держим флор каждой модели, обновляем раз в 15 минут', 'Лот выставлен ниже флора модели на ваш %', 'Бот пишет с кнопками Open lot · Pause · Stop']],
    arb: ['Пишет, когда на одном маркете подарок дешевле, чем на всех остальных, даже с учётом комиссий — купил здесь, выставил там.',
      ['Мы видим все 5 маркетов сразу', 'Лот дешевле флора каждого другого маркета с учётом комиссий', 'Бот покажет обе цены и разницу']],
    rares: ['Пишет, когда редкая модель выставлена близко к флору коллекции.',
      ['Мы знаем редкость каждой модели', 'Редкая модель выставлена около флора', 'Бот пришлёт её редкость и цену']],
    black: ['Пишет, когда подарок на фоне Black или Onyx Black продают по обычной цене.',
      ['Мы следим за флором каждого фона', 'Лот на чёрном фоне стоит почти как обычный флор', 'Бот напишет раньше, чем это заметят другие']],
    dip: ['Пишет, когда флор коллекции быстро падает — кто-то сбрасывает, можно зайти дешевле.',
      ['Мы следим за флором каждой коллекции', 'Он падает на ваш % за выбранное время', 'Бот пришлёт новый флор']],
    numbers: ['Пишет, когда выставлен подарок с особым номером — #1, #777, #1000 и подобные.',
      ['Вы выбираете шаблоны номеров', 'Появляется лот с таким номером', 'Бот пришлёт его номер и цену']],
  },
  zh: {
    sniper: ['您想要的拍品一旦以您的价格上架，立即通知您——您保存的搜索，全天候监控。',
      ['在 Search 中选择系列、模型和背景', '点击 “Overwatch this search” 并设置价格', '机器人发来消息，附带 Open lot · Pause · Stop 按钮']],
    model: ['当礼物的挂价低于其模型的地板价时通知您——通常是卖家失误或急售。',
      ['我们每15分钟更新每个模型的地板价', '有拍品低于模型地板价达到您设定的百分比', '机器人发来消息，附带 Open lot · Pause · Stop 按钮']],
    arb: ['当某个市场上的礼物比其他所有市场都便宜（扣除手续费后）时通知您——在这里买，在那里卖。',
      ['我们同时查看全部5个市场', '扣除手续费后，拍品低于其他每个市场的地板价', '机器人显示两个价格和差价']],
    rares: ['当稀有模型以接近系列地板价的价格上架时通知您。',
      ['我们知道每个模型的稀有度', '稀有模型以接近地板价的价格上架', '机器人发来它的稀有度和价格']],
    black: ['当 Black 或 Onyx Black 背景的礼物以普通价格出售时通知您。',
      ['我们追踪每种背景的地板价', '黑色背景的拍品接近普通地板价', '机器人抢在别人发现之前通知您']],
    dip: ['当系列地板价快速下跌时通知您——有人在抛售，抄底的机会。',
      ['我们监控每个系列的地板价', '在您设定的时间内下跌达到您的百分比', '机器人发来新的地板价']],
    numbers: ['当带有特殊编号的礼物上架时通知您——#1、#777、#1000 等。',
      ['您选择编号规则', '出现带该编号的拍品', '机器人发来编号和价格']],
  },
  tr: {
    sniper: ['İstediğiniz ürün sizin fiyatınızdan listelendiği anda haber verir — kayıtlı aramanız 7/24 izlenir.',
      ['Search’te koleksiyonu, modelleri ve arka planları seçin', '“Overwatch this search”e dokunup fiyatınızı belirleyin', 'Bot size Open lot · Pause · Stop düğmeleriyle yazar']],
    model: ['Bir hediye kendi modelinin taban fiyatının altında listelendiğinde haber verir — genelde satıcı hatası ya da acil satış.',
      ['Her modelin taban fiyatını 15 dakikada bir güncelliyoruz', 'Bir ürün model tabanının sizin %’niz kadar altında listelenir', 'Bot size Open lot · Pause · Stop düğmeleriyle yazar']],
    arb: ['Bir hediye bir pazarda, komisyonlardan sonra bile diğer tüm pazarlardan ucuz olduğunda haber verir — burada al, orada sat.',
      ['5 pazarın hepsini aynı anda görüyoruz', 'Komisyonlardan sonra ürün diğer her pazarın tabanının altında', 'Bot iki fiyatı ve aradaki farkı gösterir']],
    rares: ['Nadir bir model koleksiyon taban fiyatına yakın listelendiğinde haber verir.',
      ['Her modelin ne kadar nadir olduğunu biliyoruz', 'Nadir bir model tabana yakın listelenir', 'Bot nadirliğini ve fiyatını bildirir']],
    black: ['Black veya Onyx Black arka planlı bir hediye normal fiyata satıldığında haber verir.',
      ['Her arka planın taban fiyatını takip ediyoruz', 'Siyah arka planlı ürün normal tabana yakın', 'Bot kimse fark etmeden size haber verir']],
    dip: ['Koleksiyonun taban fiyatı hızla düştüğünde haber verir — biri elden çıkarıyor, dipten al.',
      ['Her koleksiyonun tabanını izliyoruz', 'Seçtiğiniz sürede sizin %’niz kadar düşer', 'Bot yeni taban fiyatını bildirir']],
    numbers: ['Özel numaralı bir hediye listelendiğinde haber verir — #1, #777, #1000 gibi.',
      ['Numara kalıplarını siz seçersiniz', 'O numaraya sahip bir ürün çıkar', 'Bot numarasını ve fiyatını bildirir']],
  },
  ar: {
    sniper: ['ينبّهك فور ظهور القطعة التي تريدها بسعرك — بحثك المحفوظ تحت المراقبة على مدار الساعة.',
      ['اختر المجموعة والنماذج والخلفيات في Search', 'اضغط “Overwatch this search” وحدّد سعرك', 'يرسل لك البوت رسالة مع أزرار Open lot · Pause · Stop']],
    model: ['ينبّهك عندما تُعرض هدية بأقل من سعر الأرضية لنموذجها — غالبًا خطأ من البائع أو بيع مستعجل.',
      ['نحدّث سعر الأرضية لكل نموذج كل 15 دقيقة', 'تُعرض قطعة بأقل من أرضية نموذجها بالنسبة التي حددتها', 'يرسل لك البوت رسالة مع أزرار Open lot · Pause · Stop']],
    arb: ['ينبّهك عندما تكون الهدية في سوق أرخص منها في كل الأسواق الأخرى حتى بعد العمولات — اشترِ هنا واعرض هناك.',
      ['نرى الأسواق الخمسة معًا', 'القطعة أقل من أرضية كل سوق آخر بعد العمولات', 'يعرض البوت السعرين والفرق بينهما']],
    rares: ['ينبّهك عندما يُعرض نموذج نادر بسعر قريب من أرضية المجموعة.',
      ['نعرف ندرة كل نموذج', 'يُعرض نموذج نادر قرب سعر الأرضية', 'يرسل البوت ندرته وسعره']],
    black: ['ينبّهك عندما تُباع هدية بخلفية Black أو Onyx Black بسعر عادي.',
      ['نتابع سعر الأرضية لكل خلفية', 'قطعة بخلفية سوداء قريبة من الأرضية العادية', 'ينبّهك البوت قبل أن يلاحظ أحد']],
    dip: ['ينبّهك عندما ينخفض سعر أرضية المجموعة بسرعة — أحدهم يبيع بكثرة، اشترِ عند الهبوط.',
      ['نراقب سعر أرضية كل مجموعة', 'ينخفض بالنسبة التي حددتها خلال المدة المختارة', 'يرسل البوت سعر الأرضية الجديد']],
    numbers: ['ينبّهك عندما تُعرض هدية برقم مميز — مثل #1 و#777 و#1000.',
      ['تختار أنماط الأرقام', 'تظهر قطعة بهذا الرقم', 'يرسل البوت رقمها وسعرها']],
  },
  fa: {
    sniper: ['به محض این‌که آیتم دلخواهتان با قیمت شما عرضه شود خبرتان می‌کند — جست‌وجوی ذخیره‌شده‌ی شما، ۲۴ ساعته زیر نظر.',
      ['در Search مجموعه، مدل‌ها و پس‌زمینه‌ها را انتخاب کنید', 'روی «Overwatch this search» بزنید و قیمتتان را تعیین کنید', 'ربات با دکمه‌های Open lot · Pause · Stop برایتان پیام می‌فرستد']],
    model: ['وقتی هدیه‌ای ارزان‌تر از کف قیمت مدل خودش عرضه شود خبرتان می‌کند — معمولاً اشتباه فروشنده یا فروش فوری است.',
      ['کف قیمت هر مدل را هر ۱۵ دقیقه به‌روز می‌کنیم', 'آیتمی به اندازه‌ی درصد شما زیر کف مدلش عرضه می‌شود', 'ربات با دکمه‌های Open lot · Pause · Stop پیام می‌دهد']],
    arb: ['وقتی هدیه‌ای در یک بازار، حتی پس از کسر کارمزد، از همه بازارهای دیگر ارزان‌تر باشد خبرتان می‌کند — این‌جا بخر، آن‌جا بفروش.',
      ['هر ۵ بازار را هم‌زمان می‌بینیم', 'پس از کسر کارمزد، آیتم زیر کف همه بازارهای دیگر است', 'ربات هر دو قیمت و اختلافشان را نشان می‌دهد']],
    rares: ['وقتی مدلی کمیاب نزدیک به کف قیمت مجموعه عرضه شود خبرتان می‌کند.',
      ['کمیابی هر مدل را می‌دانیم', 'مدلی کمیاب نزدیک کف قیمت عرضه می‌شود', 'ربات کمیابی و قیمتش را برایتان می‌فرستد']],
    black: ['وقتی هدیه‌ای با پس‌زمینه‌ی Black یا Onyx Black به قیمت معمولی فروخته شود خبرتان می‌کند.',
      ['کف قیمت هر پس‌زمینه را دنبال می‌کنیم', 'آیتمی با پس‌زمینه‌ی مشکی نزدیک کف معمولی است', 'ربات پیش از آن‌که کسی متوجه شود خبرتان می‌کند']],
    dip: ['وقتی کف قیمت مجموعه سریع پایین بیاید خبرتان می‌کند — کسی دارد می‌فروشد، در کف بخرید.',
      ['کف قیمت هر مجموعه را زیر نظر داریم', 'در بازه‌ی زمانی شما به اندازه‌ی درصد شما پایین می‌آید', 'ربات کف قیمت جدید را می‌فرستد']],
    numbers: ['وقتی هدیه‌ای با شماره‌ی خاص عرضه شود خبرتان می‌کند — مثل #1، #777، #1000.',
      ['الگوهای شماره را خودتان انتخاب می‌کنید', 'آیتمی با آن شماره ظاهر می‌شود', 'ربات شماره و قیمتش را می‌فرستد']],
  },
}

/** Описание и шаги инструмента на языке lang (нет перевода — английский). */
export function textFor(id, lang) {
  const t = TR_TEXT[lang]?.[id]
  return t ? { about: t[0], steps: t[1] } : { about: TOOL_INFO[id].about, steps: TOOL_INFO[id].steps }
}

const LANG_KEY = 'ow:lang'

/** Язык карточек: выбранный раньше, иначе язык Telegram, иначе английский. */
export function initialLang() {
  try {
    const saved = localStorage.getItem(LANG_KEY)
    if (LANGS.some(l => l.id === saved)) return saved
  } catch { /* приватный режим */ }
  const code = (window.Telegram?.WebApp?.initDataUnsafe?.user?.language_code || '').slice(0, 2)
  return LANGS.some(l => l.id === code) ? code : 'en'
}

export function saveLang(id) {
  try { localStorage.setItem(LANG_KEY, id) } catch { /* приватный режим */ }
}
