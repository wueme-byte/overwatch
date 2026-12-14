// Что показать о каждом инструменте при выборе (ToolPicker) и какие у него настройки (ToolConfig).
// 11.12.2026, макет «+ Добавить инструмент» (смесь A и B).
//   about   — что делает, одной фразой
//   steps   — как работает, 3 шага
//   example — пример срабатывания (как придёт в боте)
//   config  — поля настройки: collection (выбор одной коллекции), rarest (что поймает Rares
//             в коллекции из поля of — RarePreview, только показ),
//             chips (одно из), multi (несколько из), price (своя цена в TON)
//   search  — настраивается в Search («Overwatch this search»), шторки нет
//   server  — у инструмента есть наблюдатель на сервере (12.12: Under model, Black hunter,
//             Rares, Numbers, Floor drop, Arbitrage — комиссии маркетов в watch_match.SELL_NET).
//             Тексты выверены 12.12 с тем, что инструменты реально делают (без «мгновенно»,
//             «раньше всех» и т. п.):
//             Deploy создаёт настоящую слежку; у остальных настройки пока только в телефоне
// Серверной части пока нет ни у кого, кроме Sniper (это и есть «Overwatch this search»):
// остальные сохраняют настройки и включаются, когда для них появится наблюдатель.

// пример в подсказке «i» меняется под выбранный процент (13.12): pc('20%') → 0.2, ex(12.4, -0.2) → 9.9
const pc = v => (parseFloat(String(v).replace(',', '.')) || 0) / 100
const ex = (base, k) => Number((base * (1 + k)).toFixed(1))

const MARKETS = ['GetGems', 'MRKT', 'Portals', 'Fragment', 'Telegram']
const markets = { key: 'markets', label: 'Markets', type: 'multi', options: MARKETS, value: MARKETS }

export const TOOL_INFO = {
  sniper: {
    about: 'Save a search and set your price. When a matching lot is listed at it or lower, the bot sends you the link.',
    steps: ['Pick a collection, models and backdrops in Search', 'Tap “Overwatch this search” and set your price', 'The bot sends the lot with Open lot · Pause · Stop'],
    example: ['Myth Mask #52871 · Pink Crush', '11.60 TON · your price 12.00'],
    search: true,
  },
  target: {
    about: 'Lock onto one gift and hear about its every move: price cut or raise, a new market, sold, back on sale.',
    steps: ['Open a collection in Search', 'Hold the lot you want for a second or so', 'Pick what to catch and tap LOCK TARGET'],
    example: ['Toy Bear #4410 · MRKT', '▼ 9.80 → 9.20 TON (−6%)'],
    search: true,
  },
  model: {
    about: 'Pings you when a gift is listed below the cheapest other lot of the same model. Usually a seller’s mistake or a rush sale.',
    steps: ['We compare every new lot with its model’s floor', 'A lot is under its model floor by your %', 'The bot sends the lot with Open lot · Pause · Stop'],
    example: ['Myth Mask #52871 · Pink Crush', '11.40 TON · model floor 12.40 (−8%)'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      // 13.12: те же модели, что в Search; ничего не выбрано — все модели
      { key: 'models', label: 'Models', type: 'models', of: 'collection', info: 'Only these models. None picked — every model.' },
      { key: 'under', label: 'Min below model floor', type: 'chips', options: ['10%', '20%', '30%'], value: '10%', info: v => `Others from 12.4 TON → at ${v} you get ${ex(12.4, -pc(v))} or less.` },
      markets,
    ],
  },
  arb: {
    about: 'Pings you when a gift is cheaper on one market than on all the others, fees included. Buy here, list there.',
    steps: ['We see 5 markets at once', 'A lot is under the floor of every other market, after fees', 'The bot shows the price, the floor and the gap'],
    example: ['Toy Bear #4410 · 9.20 on MRKT', 'floor on Portals 10.40 · +11% after fees'],
    server: true,
    // одна коллекция на слежку: «все коллекции» съели бы лимит GetGems (12.12)
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'gap', label: 'Min profit after flip', type: 'chips', options: ['5%', '8%', '12%'], value: '8%', labels: { '5%': '+5%', '8%': '+8%', '12%': '+12%' }, info: v => `Buy for 10 TON → pinged if it resells for ${ex(10, pc(v))}+ after fees.` },
      { key: 'minPrice', label: 'Only lots from', type: 'chips', options: ['Any', '5 TON', '20 TON'], value: 'Any', labels: { Any: 'Any price' }, info: v => (v === 'Any' ? 'Every lot, even 1 TON ones — +8% there is pennies.' : `Lots from ${v} only — +8% there is ${(parseFloat(v) * 0.08).toFixed(1)} TON or more.`) },
      { ...markets, label: 'Buy on' },
    ],
  },
  rares: {
    about: 'Pings you when a rare model is listed near the collection floor — well below other lots of the same model.',
    steps: ['We find the two rarest tiers of the collection', 'One of their models is listed near the floor, under its own model', 'The bot sends its rarity, price and the gap'],
    example: ['Electric Skull #2210 · Clockwork 0.5%', '55.0 TON · model floor 100 (−45%)'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      // 12.12: две самые редкие категории коллекции — сервер берёт сами, здесь только показ (RarePreview)
      { key: 'rarest', label: 'What it catches', type: 'rarest', of: 'collection' },
      // 13.12: +10 % почти никогда не срабатывал — минимум +20 %
      { key: 'over', label: 'Close to floor, max', type: 'chips', options: ['20%', '40%', '60%'], value: '40%', labels: { '20%': '+20%', '40%': '+40%', '60%': '+60%' }, info: v => `Floor 42 TON → at +${v} rares up to ${ex(42, pc(v))} TON.` },
      markets,
    ],
  },
  black: {
    about: 'Pings you when a gift on Black or Onyx Black is listed well below the other black lots of the collection.',
    steps: ['We watch every black-backdrop lot of the collection', 'One is listed cheaper than the others by your %', 'The bot sends the price and the gap'],
    example: ['Myth Mask #4810 · Onyx Black', '28.0 TON · other blacks from 33.1 (−15%)'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'backdrops', label: 'Backdrops', type: 'multi', options: ['Black', 'Onyx Black'], value: ['Black', 'Onyx Black'] },
      // 13.12: дешевле других чёрных (было «близко к флору коллекции» — чёрные стоят в разы дороже, не срабатывало)
      { key: 'under', label: 'Min below other blacks', type: 'chips', options: ['10%', '15%', '25%'], value: '15%', info: v => `Other Onyx Black from 33 → at ${v} you get ${ex(33, -pc(v))} or less.` },
      markets,
    ],
  },
  dip: {
    about: 'Pings you when a collection floor falls by your % within 15 min, an hour or a day — see a sell-off as it happens.',
    steps: ['We watch the floor of the chosen collection', 'It drops by your % within your window', 'The bot sends the old and the new floor'],
    example: ['Vice Creams floor 7.90 → 6.95', '−12% in the last hour'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      { key: 'drop', label: 'Min floor drop', type: 'chips', options: ['5%', '10%', '20%'], value: '10%', labels: { '5%': '−5%', '10%': '−10%', '20%': '−20%' }, info: v => `Floor 7.8 → ${ex(7.8, -pc(v))} = −${v}.` },
      { key: 'window', label: 'Within', type: 'chips', options: ['15 min', '1 hour', '24 hours'], value: '1 hour' },
    ],
  },
  numbers: {
    about: 'Pings you when a gift with a number you collect — #1–#100, 777, 1000, 1221 — is listed at your max or lower.',
    steps: ['Pick the number patterns and your max', 'A lot with that number shows up', 'The bot sends its number and price'],
    example: ['Bonded Ring #777', '24.0 TON · your max 30'],
    server: true,
    config: [
      { key: 'collection', label: 'Collection', type: 'collection' },
      // labels — примеры прямо на кнопках (13.12); значения — как на сервере (routes/watches.py)
      { key: 'patterns', label: 'Numbers', type: 'multi', options: ['#1–#100', '777-style', 'Round 1000s', 'Mirror 1221', 'Double 301301'], value: ['#1–#100', '777-style'],
        labels: { '#1–#100': '#1 – #100', '777-style': '777 · 1111', 'Round 1000s': '1000 · 5000', 'Mirror 1221': '1221 · 70007', 'Double 301301': '301301 · 218218' },
        info: '1221 · 70007 — same both ways. 301301 — two equal halves.' },
      { key: 'maxPrice', label: 'My max price', type: 'price', info: v => (parseFloat(String(v).replace(',', '.')) > 0 ? `#61 for ${String(v).replace(',', '.')} TON or less pings you; pricier — no.` : 'E.g. 80 TON → #61 for 68 pings you, for 95 it doesn\'t.') },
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
  en: { configure: 'Configure', search: 'Set up in Search ›', off: 'Turn off', another: '+ Add another', eg: 'e.g.' },
  ru: { configure: 'Настроить', search: 'Настроить в Search ›', off: 'Выключить', another: '+ Добавить ещё', eg: 'например' },
  zh: { configure: '配置', search: '在 Search 中设置 ›', off: '关闭', another: '+ 再添加一个', eg: '例如' },
  tr: { configure: 'Ayarla', search: 'Search’te ayarla ›', off: 'Kapat', another: '+ Bir tane daha ekle', eg: 'örn.' },
  ar: { configure: 'إعداد', search: 'الإعداد في Search ›', off: 'إيقاف', another: '+ أضف آخر', eg: 'مثال' },
  fa: { configure: 'تنظیم', search: 'تنظیم در Search ›', off: 'خاموش کردن', another: '+ یکی دیگر اضافه کنید', eg: 'مثلاً' },
}

const TR_TEXT = {
  ru: {
    target: ["Возьмите один подарок в цель и узнавайте о каждом его движении: снижение или рост цены, другой маркет, продажа, снова в продаже.",
      ["Откройте коллекцию в Search", "Зажмите нужный лот примерно на секунду", "Выберите, что ловить, и нажмите LOCK TARGET"]],
    sniper: ["Сохраните поиск и задайте цену. Когда подходящий лот выставят по ней или дешевле, бот пришлёт ссылку.",
      ["Выберите коллекцию, модели и фоны в Search", "Нажмите «Overwatch this search» и задайте цену", "Бот пришлёт лот с кнопками Open lot · Pause · Stop"]],
    model: ["Пишет, когда подарок выставлен дешевле самого дешёвого лота той же модели. Обычно это ошибка продавца или срочная продажа.",
      ["Сравниваем каждый новый лот с флором его модели", "Лот дешевле флора модели на ваш %", "Бот пришлёт лот с кнопками Open lot · Pause · Stop"]],
    arb: ["Пишет, когда подарок на одном маркете дешевле, чем на всех остальных, с учётом их комиссий. Купил здесь — выставил там.",
      ["Видим 5 маркетов сразу", "Лот дешевле флора каждого другого маркета после комиссий", "Бот покажет цену, флор и разницу"]],
    rares: ["Пишет, когда редкая модель выставлена близко к флору коллекции — заметно дешевле других лотов той же модели.",
      ["Находим две самые редкие категории коллекции", "Их модель выставлена близко к флору и дешевле своей модели", "Бот пришлёт редкость, цену и разницу"]],
    black: ["Пишет, когда подарок на фоне Black или Onyx Black выставлен заметно дешевле других чёрных лотов коллекции.",
      ["Следим за всеми лотами на чёрном фоне", "Один из них дешевле остальных на ваш %", "Бот пришлёт цену и разницу"]],
    dip: ["Пишет, когда флор коллекции падает на ваш % за 15 минут, час или сутки — видно распродажу, пока она идёт.",
      ["Следим за флором выбранной коллекции", "Он падает на ваш % за выбранное время", "Бот пришлёт старый и новый флор"]],
    numbers: ["Пишет, когда выставлен подарок с номером, который вы собираете — #1–#100, 777, 1000, 1221 — по вашей цене или дешевле.",
      ["Выберите узоры номеров и свою цену", "Появляется лот с таким номером", "Бот пришлёт номер и цену"]],
  },
  zh: {
    target: ["锁定一件礼物，掌握它的每个动向：降价或涨价、换市场、售出、重新上架。",
      ["在 Search 中打开一个系列", "按住想要的拍品约一秒", "选择要追踪的事件并点击 LOCK TARGET"]],
    sniper: ["保存搜索并设置价格。有符合条件的拍品以该价格或更低价格上架时，机器人会发来链接。",
      ["在 Search 中选择系列、模型和背景", "点击 “Overwatch this search” 并设置价格", "机器人发来拍品，附带 Open lot · Pause · Stop 按钮"]],
    model: ["当礼物的挂价低于同模型其他拍品的最低价时通知您。通常是卖家失误或急售。",
      ["我们将每件新拍品与其模型的地板价比较", "拍品低于模型地板价达到您设定的百分比", "机器人发来拍品，附带 Open lot · Pause · Stop 按钮"]],
    arb: ["当某个市场上的礼物比其他所有市场都便宜（已计入各自手续费）时通知您。在这里买，在那里卖。",
      ["我们同时查看 5 个市场", "扣除手续费后，拍品低于其他每个市场的地板价", "机器人显示价格、地板价和差价"]],
    rares: ["当稀有模型以接近系列地板价、明显低于同模型其他拍品的价格上架时通知您。",
      ["我们找出系列中两个最稀有的等级", "其中的模型以接近地板价、低于同模型的价格上架", "机器人发来稀有度、价格和差价"]],
    black: ["当 Black 或 Onyx Black 背景的礼物明显低于系列中其他黑色背景拍品的价格上架时通知您。",
      ["我们关注系列中所有黑色背景拍品", "其中一件比其他便宜您设定的百分比", "机器人发来价格和差价"]],
    dip: ["当系列地板价在 15 分钟、1 小时或 1 天内下跌达到您设定的百分比时通知您——抛售发生时即可看到。",
      ["我们关注所选系列的地板价", "在您设定的时间内下跌达到您的百分比", "机器人发来原地板价和新地板价"]],
    numbers: ["当您收集的号码（#1–#100、777、1000、1221）以您的最高价或更低价格上架时通知您。",
      ["选择号码类型和您的最高价", "出现带该号码的拍品", "机器人发来号码和价格"]],
  },
  tr: {
    target: ["Tek bir hediyeyi hedefe al ve her hareketini öğren: fiyat düşüşü veya artışı, yeni pazar, satış, yeniden satışta.",
      ["Search’te bir koleksiyon aç", "İstediğin lota bir saniye kadar basılı tut", "Neyi yakalayacağını seç ve LOCK TARGET’a dokun"]],
    sniper: ["Bir aramayı kaydedin ve fiyatınızı belirleyin. Uygun bir ürün bu fiyata veya daha ucuza listelendiğinde bot size bağlantıyı gönderir.",
      ["Search’te koleksiyon, model ve arka planları seçin", "“Overwatch this search”e dokunun ve fiyatınızı belirleyin", "Bot ürünü Open lot · Pause · Stop düğmeleriyle gönderir"]],
    model: ["Bir hediye, aynı modelin diğer en ucuz ürününden daha ucuza listelendiğinde haber verir. Genellikle satıcı hatası ya da acil satıştır.",
      ["Her yeni ürünü modelinin tabanıyla karşılaştırırız", "Ürün, model tabanının yüzdeniz kadar altında", "Bot ürünü Open lot · Pause · Stop düğmeleriyle gönderir"]],
    arb: ["Bir hediye bir pazarda, komisyonları dahil diğer tüm pazarlardan ucuz olduğunda haber verir. Burada al, orada sat.",
      ["5 pazarı aynı anda görüyoruz", "Komisyonlardan sonra ürün diğer her pazarın tabanının altında", "Bot fiyatı, tabanı ve farkı gösterir"]],
    rares: ["Nadir bir model koleksiyon tabanına yakın, aynı modelin diğer ilanlarından belirgin şekilde ucuz listelendiğinde haber verir.",
      ["Koleksiyonun en nadir iki kademesini buluruz", "Bir modeli tabana yakın ve kendi modelinden ucuz listelenir", "Bot nadirliği, fiyatı ve farkı gönderir"]],
    black: ["Black veya Onyx Black arka planlı bir hediye koleksiyondaki diğer siyah ilanlardan belirgin şekilde ucuz listelendiğinde haber verir.",
      ["Koleksiyondaki tüm siyah arka planlı ilanları izliyoruz", "Biri diğerlerinden yüzdeniz kadar ucuz", "Bot fiyatı ve farkı gönderir"]],
    dip: ["Koleksiyon tabanı 15 dakika, bir saat veya bir gün içinde yüzdeniz kadar düştüğünde haber verir — satış dalgasını olurken görün.",
      ["Seçilen koleksiyonun tabanını izliyoruz", "Seçtiğiniz sürede yüzdeniz kadar düşer", "Bot eski ve yeni tabanı gönderir"]],
    numbers: ["Topladığınız bir numaraya sahip hediye — #1–#100, 777, 1000, 1221 — en yüksek fiyatınıza veya daha ucuza listelendiğinde haber verir.",
      ["Numara türlerini ve en yüksek fiyatınızı seçin", "O numaralı bir ürün çıkar", "Bot numarasını ve fiyatını gönderir"]],
  },
  ar: {
    target: ["اختر هدية واحدة هدفًا واعرف كل تحرّك لها: خفض السعر أو رفعه، سوق آخر، البيع، العودة إلى البيع.",
      ["افتح مجموعة في Search", "اضغط مطولًا على القطعة نحو ثانية", "اختر ما تريد رصده واضغط LOCK TARGET"]],
    sniper: ["احفظ بحثًا وحدد سعرك. عندما تُعرض قطعة مطابقة بهذا السعر أو أقل، يرسل لك البوت الرابط.",
      ["اختر المجموعة والنماذج والخلفيات في Search", "اضغط “Overwatch this search” وحدد سعرك", "يرسل البوت القطعة مع أزرار Open lot · Pause · Stop"]],
    model: ["ينبّهك عندما تُعرض هدية بأقل من أرخص قطعة أخرى من النموذج نفسه. غالبًا خطأ من البائع أو بيع مستعجل.",
      ["نقارن كل قطعة جديدة بأرضية نموذجها", "القطعة أقل من أرضية النموذج بنسبتك", "يرسل البوت القطعة مع أزرار Open lot · Pause · Stop"]],
    arb: ["ينبّهك عندما تكون الهدية في سوق أرخص منها في كل الأسواق الأخرى، مع احتساب عمولاتها. اشترِ هنا واعرض هناك.",
      ["نرى 5 أسواق معًا", "القطعة أقل من أرضية كل سوق آخر بعد العمولات", "يعرض البوت السعر والأرضية والفرق"]],
    rares: ["ينبّهك عندما يُعرض نموذج نادر بسعر قريب من أرضية المجموعة وأرخص بوضوح من بقية قطع النموذج نفسه.",
      ["نحدد أندر فئتين في المجموعة", "يُعرض أحد نماذجهما قرب الأرضية وأرخص من نموذجه", "يرسل البوت الندرة والسعر والفرق"]],
    black: ["ينبّهك عندما تُعرض هدية بخلفية Black أو Onyx Black أرخص بوضوح من بقية القطع السوداء في المجموعة.",
      ["نراقب كل القطع ذات الخلفية السوداء", "إحداها أرخص من البقية بنسبتك", "يرسل البوت السعر والفرق"]],
    dip: ["ينبّهك عندما تنخفض أرضية المجموعة بنسبتك خلال 15 دقيقة أو ساعة أو يوم — لترى موجة البيع وهي تحدث.",
      ["نراقب أرضية المجموعة المختارة", "تنخفض بنسبتك خلال المدة التي اخترتها", "يرسل البوت الأرضية القديمة والجديدة"]],
    numbers: ["ينبّهك عندما تُعرض هدية برقم تجمعه — ‎#1–#100 و777 و1000 و1221 — بحدّك الأقصى أو أقل.",
      ["اختر أنماط الأرقام وحدّك الأقصى", "تظهر قطعة بهذا الرقم", "يرسل البوت رقمها وسعرها"]],
  },
  fa: {
    target: ["یک هدیه را هدف بگیرید و از هر حرکتش باخبر شوید: کاهش یا افزایش قیمت، بازار دیگر، فروش، عرضهٔ دوباره.",
      ["یک کلکسیون را در Search باز کنید", "روی لات موردنظر حدود یک ثانیه نگه دارید", "انتخاب کنید چه چیزی را بگیرد و LOCK TARGET را بزنید"]],
    sniper: ["یک جست‌وجو را ذخیره و قیمتتان را تعیین کنید. وقتی آیتم مناسبی با همین قیمت یا ارزان‌تر عرضه شود، ربات لینکش را می‌فرستد.",
      ["در Search مجموعه، مدل‌ها و پس‌زمینه‌ها را انتخاب کنید", "روی “Overwatch this search” بزنید و قیمت را تعیین کنید", "ربات آیتم را با دکمه‌های Open lot · Pause · Stop می‌فرستد"]],
    model: ["وقتی هدیه‌ای ارزان‌تر از ارزان‌ترین آیتم دیگرِ همان مدل عرضه شود خبرتان می‌کند. معمولاً اشتباه فروشنده یا فروش فوری است.",
      ["هر آیتم جدید را با کف قیمت مدلش مقایسه می‌کنیم", "آیتم به اندازهٔ درصد شما زیر کف مدل است", "ربات آیتم را با دکمه‌های Open lot · Pause · Stop می‌فرستد"]],
    arb: ["وقتی هدیه‌ای در یک بازار، با احتساب کارمزدها، از همهٔ بازارهای دیگر ارزان‌تر باشد خبرتان می‌کند. این‌جا بخر، آن‌جا بفروش.",
      ["۵ بازار را هم‌زمان می‌بینیم", "پس از کسر کارمزد، آیتم زیر کف همهٔ بازارهای دیگر است", "ربات قیمت، کف و اختلاف را نشان می‌دهد"]],
    rares: ["وقتی مدلی کمیاب نزدیک کف مجموعه و آشکارا ارزان‌تر از دیگر آیتم‌های همان مدل عرضه شود خبرتان می‌کند.",
      ["دو ردهٔ کمیاب‌ترِ مجموعه را پیدا می‌کنیم", "مدلی از آن‌ها نزدیک کف و ارزان‌تر از مدل خودش عرضه می‌شود", "ربات کمیابی، قیمت و فاصله را می‌فرستد"]],
    black: ["وقتی هدیه‌ای با پس‌زمینهٔ Black یا Onyx Black آشکارا ارزان‌تر از دیگر آیتم‌های سیاه مجموعه عرضه شود خبرتان می‌کند.",
      ["همهٔ آیتم‌های پس‌زمینهٔ سیاه را دنبال می‌کنیم", "یکی به اندازهٔ درصد شما ارزان‌تر از بقیه است", "ربات قیمت و فاصله را می‌فرستد"]],
    dip: ["وقتی کف مجموعه در ۱۵ دقیقه، یک ساعت یا یک روز به اندازهٔ درصد شما پایین بیاید خبرتان می‌کند — موج فروش را همان لحظه ببینید.",
      ["کف مجموعهٔ انتخابی را دنبال می‌کنیم", "در بازهٔ انتخابی به اندازهٔ درصد شما پایین می‌آید", "ربات کف قبلی و جدید را می‌فرستد"]],
    numbers: ["وقتی هدیه‌ای با شماره‌ای که جمع می‌کنید — ‎#1–#100، 777، 1000، 1221 — با سقف قیمت شما یا ارزان‌تر عرضه شود خبرتان می‌کند.",
      ["الگوهای شماره و سقف قیمتتان را انتخاب کنید", "آیتمی با آن شماره ظاهر می‌شود", "ربات شماره و قیمتش را می‌فرستد"]],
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
