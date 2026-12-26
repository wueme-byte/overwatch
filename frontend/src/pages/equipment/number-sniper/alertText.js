// Экраны ALERT на 7 языках. {n} — номер, {g} — подарок, {k} — сколько осталось.
// Сообщения бота — на сервере, number_sniper/alert_text.py: слова там и тут одни и те же.
export const ALERT_TEXT = {
  en: {
    falls: 'Price falls to {k} ⭐ by', noGift: 'You do not have this gift yet. Get one before your number comes up.',
    ask: 'Wait for {n}?', askSub: 'We watch the numbers. When yours is next, the bot calls you and you tap Upgrade yourself.',
    left: 'Numbers to go', time: 'About', price: 'You pay in Telegram', chance: 'Chance', good: 'Good', fair: 'Fair', low: 'Low',
    lowNote: 'Many people want this number, or numbers go too fast here.', risk: 'If someone is faster, you may get the next number.',
    go: 'Call me', going: 'Starting…', free: 'Free. You can close the app', unknown: 'Not known yet',
    wait: '{k} to go until {n}', waitSub: 'The bot will write to you in time. Keep Telegram notifications on.',
    ready: 'Get ready: {k} to go', next: 'Tap now!', nextSub: '{n} is next. Tap the price in Telegram.',
    s1: 'Open your gift', s1t: 'In Telegram: your profile, Gifts, {g}.', s2: 'Tap Upgrade', s2t: 'You will see the price. Do not tap it yet.', s3: 'Wait for the signal', s3t: 'The bot writes “Tap now”. Then tap the price.',
    hit: '{n} is yours!', miss: 'You got {n}', missSub: 'Someone was a moment faster. The gift stays yours.', passed: '{n} is taken', passedSub: 'You spent nothing if you did not tap.',
    stop: 'Stop waiting', sure: 'Sure?', done: 'Done',
    e_taken: 'Someone on Overwatch is already waiting for this number. Pick another one.', e_no_gift: 'No gift of this kind is ready to upgrade.', e_many: 'You already wait for 5 numbers.', e_gone: 'This number just went by. Pick another one.', e_no_chat: 'The bot cannot write to you. Open @Overwatch_Gifts_bot, press Start and try again.', e_other: 'No connection. Try again in a minute.',
  },
  ru: {
    falls: 'Цена упадёт до {k} ⭐ к', noGift: 'У тебя пока нет этого подарка. Он нужен до того, как подойдёт твой номер.',
    ask: 'Ждать {n}?', askSub: 'Мы следим за номерами. Когда твой будет следующим, бот позовёт, а «Улучшить» нажмёшь ты.',
    left: 'Осталось номеров', time: 'Примерно через', price: 'Заплатишь в Telegram', chance: 'Шанс', good: 'Хороший', fair: 'Средний', low: 'Низкий',
    lowNote: 'Этот номер хотят многие, или номера здесь идут слишком быстро.', risk: 'Если кто-то успеет раньше, тебе может достаться соседний номер.',
    go: 'Позвать меня', going: 'Запускаю…', free: 'Бесплатно. Приложение можно закрыть', unknown: 'Пока неизвестно',
    wait: 'До {n} осталось {k}', waitSub: 'Бот напишет вовремя. Не выключай уведомления Telegram.',
    ready: 'Приготовься: осталось {k}', next: 'Жми сейчас!', nextSub: 'Следующий номер {n}. Нажми цену в Telegram.',
    s1: 'Открой свой подарок', s1t: 'В Telegram: твой профиль, Подарки, {g}.', s2: 'Нажми «Улучшить»', s2t: 'Появится цена. Её пока не нажимай.', s3: 'Жди сигнал', s3t: 'Бот напишет «Жми сейчас». Тогда нажми цену.',
    hit: '{n} твой!', miss: 'Тебе достался {n}', missSub: 'Кто-то успел на миг раньше. Подарок остался у тебя.', passed: '{n} уже забрали', passedSub: 'Если не нажимал, ты ничего не потратил.',
    stop: 'Не ждать', sure: 'Точно?', done: 'Готово',
    e_taken: 'Этот номер в Overwatch уже кто-то ждёт. Выбери другой.', e_no_gift: 'У тебя нет такого подарка, готового к улучшению.', e_many: 'Ты уже ждёшь 5 номеров.', e_gone: 'Этот номер только что прошёл. Выбери другой.', e_no_chat: 'Бот не может тебе написать. Открой @Overwatch_Gifts_bot, нажми Start и попробуй снова.', e_other: 'Нет связи. Попробуй через минуту.',
  },
  uk: {
    falls: 'Ціна впаде до {k} ⭐ до', noGift: 'У тебе ще немає цього подарунка. Він потрібен до того, як підійде твій номер.',
    ask: 'Чекати {n}?', askSub: 'Ми стежимо за номерами. Коли твій буде наступним, бот покличе, а «Покращити» натиснеш ти.',
    left: 'Залишилося номерів', time: 'Приблизно через', price: 'Заплатиш у Telegram', chance: 'Шанс', good: 'Хороший', fair: 'Середній', low: 'Низький',
    lowNote: 'Цей номер хочуть багато людей, або номери тут ідуть надто швидко.', risk: 'Якщо хтось встигне раніше, тобі може дістатися сусідній номер.',
    go: 'Покликати мене', going: 'Запускаю…', free: 'Безкоштовно. Застосунок можна закрити', unknown: 'Поки невідомо',
    wait: 'До {n} залишилося {k}', waitSub: 'Бот напише вчасно. Не вимикай сповіщення Telegram.',
    ready: 'Приготуйся: залишилося {k}', next: 'Тисни зараз!', nextSub: 'Наступний номер {n}. Натисни ціну в Telegram.',
    s1: 'Відкрий свій подарунок', s1t: 'У Telegram: твій профіль, Подарунки, {g}.', s2: 'Натисни «Покращити»', s2t: 'З’явиться ціна. Її поки не натискай.', s3: 'Чекай на сигнал', s3t: 'Бот напише «Тисни зараз». Тоді натисни ціну.',
    hit: '{n} твій!', miss: 'Тобі дістався {n}', missSub: 'Хтось встиг на мить раніше. Подарунок залишився у тебе.', passed: '{n} уже забрали', passedSub: 'Якщо не натискав, ти нічого не витратив.',
    stop: 'Не чекати', sure: 'Точно?', done: 'Готово',
    e_taken: 'На цей номер в Overwatch уже хтось чекає. Обери інший.', e_no_gift: 'У тебе немає такого подарунка, готового до покращення.', e_many: 'Ти вже чекаєш на 5 номерів.', e_gone: 'Цей номер щойно пройшов. Обери інший.', e_no_chat: 'Бот не може тобі написати. Відкрий @Overwatch_Gifts_bot, натисни Start і спробуй знову.', e_other: 'Немає зв’язку. Спробуй за хвилину.',
  },
  zh: {
    falls: '价格降至 {k} ⭐', noGift: '你还没有这个礼物。请在你的编号到来之前准备好。',
    ask: '等待 {n}？', askSub: '我们盯着编号。轮到你的编号时，机器人会叫你，由你自己点击升级。',
    left: '还差编号', time: '大约', price: '在 Telegram 支付', chance: '机会', good: '较高', fair: '一般', low: '较低',
    lowNote: '很多人想要这个编号，或者这里的编号走得太快。', risk: '如果别人更快，你可能会得到下一个编号。',
    go: '到时叫我', going: '正在启动…', free: '免费，可以关闭应用', unknown: '暂时未知',
    wait: '距离 {n} 还差 {k} 个', waitSub: '机器人会及时通知你。请保持 Telegram 通知开启。',
    ready: '准备好：还差 {k} 个', next: '现在点击！', nextSub: '下一个就是 {n}，在 Telegram 中点击价格。',
    s1: '打开你的礼物', s1t: '在 Telegram：你的个人资料 → 礼物 → {g}。', s2: '点击升级', s2t: '会显示价格，先不要点。', s3: '等待信号', s3t: '机器人发来“现在点击”后，再点价格。',
    hit: '{n} 是你的了！', miss: '你得到了 {n}', missSub: '别人快了一步。礼物仍然是你的。', passed: '{n} 已被拿走', passedSub: '如果没有点击，就没有任何花费。',
    stop: '不再等待', sure: '确定？', done: '完成',
    e_taken: 'Overwatch 上已有人在等这个编号，请换一个。', e_no_gift: '你没有可升级的这种礼物。', e_many: '你已经在等 5 个编号。', e_gone: '这个编号刚刚过去，请换一个。', e_no_chat: '机器人无法给你发消息。请打开 @Overwatch_Gifts_bot，点击 Start 后重试。', e_other: '没有连接，请稍后再试。',
  },
  tr: {
    falls: 'Fiyat {k} ⭐ olur', noGift: 'Bu hediye henüz sende yok. Numaran gelmeden önce edinmelisin.',
    ask: '{n} beklensin mi?', askSub: 'Numaraları biz izleriz. Sıra seninkine gelince bot seni çağırır, Yükselt’e sen dokunursun.',
    left: 'Kalan numara', time: 'Yaklaşık', price: 'Telegram’da ödersin', chance: 'Şans', good: 'İyi', fair: 'Orta', low: 'Düşük',
    lowNote: 'Bu numarayı çok kişi istiyor ya da numaralar burada çok hızlı ilerliyor.', risk: 'Biri daha hızlı olursa sana sonraki numara gelebilir.',
    go: 'Beni çağır', going: 'Başlıyor…', free: 'Ücretsiz. Uygulamayı kapatabilirsin', unknown: 'Henüz bilinmiyor',
    wait: '{n} için kalan: {k}', waitSub: 'Bot zamanında yazar. Telegram bildirimlerini açık tut.',
    ready: 'Hazırlan: kalan {k}', next: 'Şimdi dokun!', nextSub: 'Sıradaki {n}. Telegram’da fiyata dokun.',
    s1: 'Hediyeni aç', s1t: 'Telegram’da: profilin, Hediyeler, {g}.', s2: 'Yükselt’e dokun', s2t: 'Fiyat görünür. Henüz ona dokunma.', s3: 'Sinyali bekle', s3t: 'Bot “Şimdi dokun” yazınca fiyata dokun.',
    hit: '{n} senin!', miss: 'Sana {n} geldi', missSub: 'Biri bir an daha hızlıydı. Hediye hâlâ senin.', passed: '{n} alındı', passedSub: 'Dokunmadıysan hiçbir şey harcamadın.',
    stop: 'Beklemeyi bırak', sure: 'Emin misin?', done: 'Tamam',
    e_taken: 'Overwatch’ta biri bu numarayı zaten bekliyor. Başka bir numara seç.', e_no_gift: 'Yükseltmeye hazır böyle bir hediyen yok.', e_many: 'Zaten 5 numara bekliyorsun.', e_gone: 'Bu numara az önce geçti. Başka bir numara seç.', e_no_chat: 'Bot sana yazamıyor. @Overwatch_Gifts_bot’u aç, Start’a bas ve tekrar dene.', e_other: 'Bağlantı yok. Bir dakika sonra dene.',
  },
  ar: {
    falls: 'ينخفض السعر إلى {k} ⭐', noGift: 'ليست لديك هذه الهدية بعد. تحتاجها قبل أن يحين رقمك.',
    ask: 'هل ننتظر {n}؟', askSub: 'نحن نراقب الأرقام. عندما يحين رقمك يناديك البوت، وتضغط ترقية بنفسك.',
    left: 'الأرقام المتبقية', time: 'بعد حوالي', price: 'تدفع في Telegram', chance: 'الفرصة', good: 'جيدة', fair: 'متوسطة', low: 'ضعيفة',
    lowNote: 'كثيرون يريدون هذا الرقم، أو أن الأرقام هنا سريعة جدًا.', risk: 'إذا سبقك أحد فقد تحصل على الرقم التالي.',
    go: 'نادِني', going: 'جارٍ البدء…', free: 'مجانًا. يمكنك إغلاق التطبيق', unknown: 'غير معروف بعد',
    wait: 'يتبقى {k} حتى {n}', waitSub: 'سيكتب لك البوت في الوقت المناسب. أبقِ إشعارات Telegram مفعّلة.',
    ready: 'استعد: يتبقى {k}', next: 'اضغط الآن!', nextSub: 'الرقم التالي {n}. اضغط السعر في Telegram.',
    s1: 'افتح هديتك', s1t: 'في Telegram: ملفك الشخصي، الهدايا، {g}.', s2: 'اضغط ترقية', s2t: 'سيظهر السعر. لا تضغطه الآن.', s3: 'انتظر الإشارة', s3t: 'عندما يكتب البوت «اضغط الآن» اضغط السعر.',
    hit: '{n} لك!', miss: 'حصلت على {n}', missSub: 'سبقك أحدهم بلحظة. الهدية ما زالت لك.', passed: 'تم أخذ {n}', passedSub: 'إذا لم تضغط فلم تنفق شيئًا.',
    stop: 'إيقاف الانتظار', sure: 'متأكد؟', done: 'تم',
    e_taken: 'هناك من ينتظر هذا الرقم في Overwatch. اختر رقمًا آخر.', e_no_gift: 'ليس لديك هدية من هذا النوع جاهزة للترقية.', e_many: 'أنت تنتظر 5 أرقام بالفعل.', e_gone: 'مرّ هذا الرقم للتو. اختر رقمًا آخر.', e_no_chat: 'لا يستطيع البوت مراسلتك. افتح ‎@Overwatch_Gifts_bot واضغط Start ثم حاول مجددًا.', e_other: 'لا يوجد اتصال. حاول بعد دقيقة.',
  },
  fa: {
    falls: 'قیمت به {k} ⭐ می‌رسد', noGift: 'هنوز این هدیه را نداری. باید پیش از رسیدن شماره‌ات آن را داشته باشی.',
    ask: 'منتظر {n} بمانیم؟', askSub: 'ما شماره‌ها را زیر نظر داریم. وقتی نوبت شمارهٔ تو شد ربات خبرت می‌کند و خودت ارتقا را می‌زنی.',
    left: 'شماره‌های باقی‌مانده', time: 'حدود', price: 'در تلگرام می‌پردازی', chance: 'شانس', good: 'خوب', fair: 'متوسط', low: 'کم',
    lowNote: 'خیلی‌ها این شماره را می‌خواهند، یا شماره‌ها اینجا خیلی سریع جلو می‌روند.', risk: 'اگر کسی سریع‌تر باشد، شاید شمارهٔ بعدی به تو برسد.',
    go: 'خبرم کن', going: 'در حال شروع…', free: 'رایگان. می‌توانی برنامه را ببندی', unknown: 'هنوز معلوم نیست',
    wait: '{k} تا {n} مانده', waitSub: 'ربات به‌موقع پیام می‌دهد. اعلان‌های تلگرام را روشن نگه دار.',
    ready: 'آماده باش: {k} مانده', next: 'همین حالا بزن!', nextSub: 'شمارهٔ بعدی {n} است. در تلگرام روی قیمت بزن.',
    s1: 'هدیه‌ات را باز کن', s1t: 'در تلگرام: نمایه‌ات، هدیه‌ها، {g}.', s2: 'ارتقا را بزن', s2t: 'قیمت را می‌بینی. فعلاً روی آن نزن.', s3: 'منتظر علامت باش', s3t: 'وقتی ربات نوشت «همین حالا بزن»، روی قیمت بزن.',
    hit: '{n} مال توست!', miss: '{n} به تو رسید', missSub: 'یک نفر لحظه‌ای سریع‌تر بود. هدیه هنوز مال توست.', passed: '{n} گرفته شد', passedSub: 'اگر نزده باشی، چیزی خرج نکرده‌ای.',
    stop: 'دیگر منتظر نمان', sure: 'مطمئنی؟', done: 'تمام',
    e_taken: 'یک نفر در Overwatch منتظر این شماره است. شمارهٔ دیگری انتخاب کن.', e_no_gift: 'هدیه‌ای از این نوع که آمادهٔ ارتقا باشد نداری.', e_many: 'همین حالا منتظر ۵ شماره هستی.', e_gone: 'این شماره همین الان رد شد. شمارهٔ دیگری انتخاب کن.', e_no_chat: 'ربات نمی‌تواند به تو پیام بدهد. ‎@Overwatch_Gifts_bot را باز کن، Start را بزن و دوباره امتحان کن.', e_other: 'اتصال نیست. یک دقیقهٔ دیگر امتحان کن.',
  },
}

const LTR = s => `\u2066${s}\u2069`                    // номер и название — слева направо и в арабском

export const fill = (text, { n, g, k }) => text.replace('{n}', LTR(`#${n}`)).replace('{g}', LTR(g)).replace('{k}', k)

/** «11 часов» на языке человека; скорости нет — null. */
export function about(left, rate, lang) {
  if (!(rate > 0)) return null
  const min = (left + 1) / rate / 60
  const [v, unit] = min < 90 ? [min, 'minute'] : min < 48 * 60 ? [min / 60, 'hour'] : [min / 1440, 'day']
  return new Intl.NumberFormat(lang, { style: 'unit', unit, unitDisplay: 'long', maximumFractionDigits: 0, numberingSystem: 'latn' }).format(Math.max(1, Math.round(v)))
}
