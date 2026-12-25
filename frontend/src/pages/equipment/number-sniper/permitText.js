// Как дать боту права: названия пунктов — буква в букву как в Telegram (translations.telegram.org, 26.12.2026),
// отдельно Android и iPhone там, где они расходятся. {a} {c} {o} {g} в текстах — эти самые названия,
// {b} — бот приложения: чат с ним есть у каждого, его и отмечают (права при этом у снайпера, не у него).

// a — Account (Android), e — Edit (iPhone), c — Chat Automation, o — Only selected chats, g — раздел подарков,
// rights — пункты раздела по порядку: смотреть, обменивать, настраивать, улучшать, отправлять звёзды
const NAMES = {
  en: { a: 'Account', e: 'Edit', c: 'Chat Automation', o: 'Only selected chats', g: 'Manage Gifts and Stars', rights: ['View Gifts and Stars', 'Convert Gifts to Stars', 'Change Gift Settings', 'Transfer and Upgrade Gifts', 'Transfer Stars'] },
  ru: { a: 'Аккаунт', e: 'Изм.', c: 'Автоматизация чатов', o: 'Только выбранные чаты', g: 'Подарки и звёзды', rights: ['Просмотр подарков и звёзд', 'Обмен подарков на звёзды', 'Настройка подарков', 'Передача, улучшение подарков', 'Отправка звёзд'] },
  uk: { a: 'Акаунт', e: 'Змінити', c: 'Автоматизація чатів', o: 'Тільки вибрані чати', g: 'Подарунки й зірки', rights: ['Переглядати подарунки й зірки', 'Обмінювати подарунки на зірки', 'Налаштовувати подарунки', 'Передавати/покращувати подарунки', 'Передавати зірки'] },
  zh: { a: '账号', e: '编辑', c: '聊天自动化', o: '仅所选的聊天', g: '管理礼物或星星', rights: ['查看礼物和星星', '将礼物兑换成星星', '更改礼物设置', '转让和升级礼物', '转让星星'] },
  tr: { a: 'Hesap', e: 'Düzenle', c: 'Sohbet Otomasyonu', o: 'Yalnızca seçili sohbetler', g: 'Hediyeleri ve Yıldızları Yönet', rights: ['Hediyeleri ve Yıldızları Görüntüle', 'Hediyeleri Yıldızlara Dönüştür', 'Hediye Ayarlarını Değiştir', 'Hediyeleri Transfer Et ve Yükselt', 'Yıldızları Transfer Et'] },
  ar: { a: 'الحساب', e: 'تحرير', c: 'المحادثة الآلية', o: 'المحادثات المحددة فقط', g: 'إدارة الهدايا والنجوم', rights: ['عرض الهدايا والنجوم', 'تحويل الهدايا إلى نجوم', 'تغيير إعدادات الهدية', 'إرسال وترقية الهدايا', 'إرسال النجوم'] },
  fa: { a: 'حساب کاربری', e: 'ویرایش', c: 'خودکارسازی گفتگو', o: 'فقط گفتگوهای انتخاب شده', g: 'مدیریت هدیه‌ها و ستاره‌ها', rights: ['مشاهده هدیه‌ها و ستاره‌ها', 'تبدیل هدیه‌ها به ستاره', 'تغییر دادن تنظیمات هدیه', 'انتقال و ارتقاء هدیه‌ها', 'انتقال ستاره‌ها'] },
}
const ON_IPHONE = {
  en: { o: 'Only Selected Chats' },
  ru: { rights: ['Просмотр подарков и звёзд', 'Обмен подарков на звёзды', 'Изменение настроек подарков', 'Передача и улучшение подарков', 'Отправка звёзд'] },
  uk: { o: 'Лише вибрані чати' },
  zh: { o: '仅选出的聊天' },
  tr: { o: 'Sadece Seçili Sohbetler' },
}

const TEXT = {
  en: {
    title: 'Connect your gifts', sub: 'Free, no Premium needed. The bot will only see your gifts.',
    almost: 'Almost done', almostSub: 'The bot is connected. Let it see your gifts.',
    copyOpen: 'Copy name and open settings', open: 'Open settings', noCopy: 'Could not copy. Type the name by hand:',
    find: 'Find {c}', android: 'Tap {a}, scroll down and tap {c}.', iphone: 'Scroll down and tap {c}. No such item? Tap {e} at the top right.',
    add: 'Add the bot', addText: 'Paste the name. Choose {o} and pick only {b}.',
    one: 'Tick one box', three: 'Tick these boxes', tickText: 'Tap {g} to open the list.', leave: 'Leave the switch on the right alone, it turns on everything.',
    allow: 'Allow the upgrade', allowSub: 'Two more boxes, and the bot can upgrade a gift for you.',
    warn: 'Telegram will warn that the bot could give away your gifts and Stars. We only upgrade the gifts you confirm. After the hunt you can untick both.',
    wait: 'Done? This page updates by itself', practice: 'Try practice first',
  },
  ru: {
    title: 'Подключи подарки', sub: 'Бесплатно и без Premium. Бот будет только видеть твои подарки.',
    almost: 'Почти готово', almostSub: 'Бот подключён. Разреши ему видеть подарки.',
    copyOpen: 'Скопировать имя и открыть настройки', open: 'Открыть настройки', noCopy: 'Не скопировалось. Введи имя вручную:',
    find: 'Найди пункт «{c}»', android: 'Нажми {a}, пролистай вниз и нажми {c}.', iphone: 'Пролистай вниз и нажми {c}. Нет такого пункта? Нажми {e} справа вверху.',
    add: 'Добавь бота', addText: 'Вставь имя. Выбери {o} и отметь только {b}.',
    one: 'Поставь одну галочку', three: 'Поставь эти галочки', tickText: 'Нажми {g}, откроется список.', leave: 'Переключатель справа не трогай: он включает всё сразу.',
    allow: 'Разреши улучшение', allowSub: 'Ещё две галочки, и бот сможет улучшить подарок за тебя.',
    warn: 'Telegram предупредит, что бот сможет отдать твои подарки и звёзды. Мы только улучшаем подарки, которые ты подтвердишь. После охоты обе галочки можно снять.',
    wait: 'Готово? Страница обновится сама', practice: 'Сначала потренироваться',
  },
  uk: {
    title: 'Підключи подарунки', sub: 'Безкоштовно й без Premium. Бот лише бачитиме твої подарунки.',
    almost: 'Майже готово', almostSub: 'Бота підключено. Дозволь йому бачити подарунки.',
    copyOpen: 'Скопіювати ім’я та відкрити налаштування', open: 'Відкрити налаштування', noCopy: 'Не скопіювалося. Введи ім’я вручну:',
    find: 'Знайди пункт «{c}»', android: 'Натисни {a}, прокрути вниз і натисни {c}.', iphone: 'Прокрути вниз і натисни {c}. Немає такого пункту? Натисни {e} вгорі праворуч.',
    add: 'Додай бота', addText: 'Встав ім’я. Обери {o} і познач лише {b}.',
    one: 'Постав одну галочку', three: 'Постав ці галочки', tickText: 'Натисни {g}, відкриється список.', leave: 'Перемикач праворуч не чіпай: він вмикає все одразу.',
    allow: 'Дозволь покращення', allowSub: 'Ще дві галочки, і бот зможе покращити подарунок за тебе.',
    warn: 'Telegram попередить, що бот зможе віддати твої подарунки й зірки. Ми лише покращуємо подарунки, які ти підтвердиш. Після полювання обидві галочки можна зняти.',
    wait: 'Готово? Сторінка оновиться сама', practice: 'Спочатку потренуватися',
  },
  zh: {
    title: '连接你的礼物', sub: '免费，无需 Premium。机器人只能查看你的礼物。',
    almost: '马上就好', almostSub: '机器人已连接，请允许它查看礼物。',
    copyOpen: '复制名称并打开设置', open: '打开设置', noCopy: '复制失败，请手动输入：',
    find: '找到“{c}”', android: '点击 {a}，向下滑动，再点击 {c}。', iphone: '向下滑动，点击 {c}。找不到？点击右上角的 {e}。',
    add: '添加机器人', addText: '粘贴名称，选择 {o}，只勾选 {b}。',
    one: '勾选一项', three: '勾选这些项', tickText: '点击 {g} 展开列表。', leave: '不要动右侧的开关，它会打开全部权限。',
    allow: '允许升级', allowSub: '再勾选两项，机器人就能替你升级礼物。',
    warn: 'Telegram 会提示机器人可以转出你的礼物和星星。我们只升级你确认的礼物。狩猎结束后可以取消这两项。',
    wait: '完成了？页面会自动更新', practice: '先练习一下',
  },
  tr: {
    title: 'Hediyelerini bağla', sub: 'Ücretsiz, Premium gerekmez. Bot yalnızca hediyelerini görür.',
    almost: 'Neredeyse bitti', almostSub: 'Bot bağlandı. Hediyelerini görmesine izin ver.',
    copyOpen: 'Adı kopyala ve ayarları aç', open: 'Ayarları aç', noCopy: 'Kopyalanamadı. Adı elle yaz:',
    find: '“{c}” bölümünü bul', android: '{a} bölümüne gir, aşağı kaydır ve {c} seçeneğine dokun.', iphone: 'Aşağı kaydır ve {c} seçeneğine dokun. Göremiyor musun? Sağ üstteki {e} düğmesine dokun.',
    add: 'Botu ekle', addText: 'Adı yapıştır. {o} seçeneğini seç ve yalnızca {b} sohbetini işaretle.',
    one: 'Bir kutuyu işaretle', three: 'Bu kutuları işaretle', tickText: 'Listeyi açmak için {g} bölümüne dokun.', leave: 'Sağdaki anahtara dokunma, hepsini birden açar.',
    allow: 'Yükseltmeye izin ver', allowSub: 'İki kutu daha işaretle, bot hediyeni senin yerine yükseltebilsin.',
    warn: 'Telegram, botun hediyelerini ve Yıldızlarını başkasına verebileceği konusunda uyarır. Biz yalnızca onayladığın hediyeleri yükseltiriz. Avdan sonra iki kutuyu da kaldırabilirsin.',
    wait: 'Bitti mi? Sayfa kendiliğinden yenilenir', practice: 'Önce alıştırma yap',
  },
  ar: {
    title: 'اربط هداياك', sub: 'مجانًا وبدون Premium. البوت يرى هداياك فقط.',
    almost: 'اقتربنا من النهاية', almostSub: 'تم ربط البوت. اسمح له برؤية هداياك.',
    copyOpen: 'انسخ الاسم وافتح الإعدادات', open: 'افتح الإعدادات', noCopy: 'تعذّر النسخ. اكتب الاسم يدويًا:',
    find: 'ابحث عن «{c}»', android: 'اضغط {a}، ثم مرّر للأسفل واضغط {c}.', iphone: 'مرّر للأسفل واضغط {c}. لا تجده؟ اضغط {e} في الأعلى.',
    add: 'أضف البوت', addText: 'الصق الاسم. اختر {o} وحدّد {b} فقط.',
    one: 'فعّل خيارًا واحدًا', three: 'فعّل هذه الخيارات', tickText: 'اضغط {g} لفتح القائمة.', leave: 'لا تلمس المفتاح الجانبي، فهو يفعّل كل شيء.',
    allow: 'اسمح بالترقية', allowSub: 'خياران إضافيان ويستطيع البوت ترقية الهدية نيابةً عنك.',
    warn: 'سيحذّرك Telegram من أن البوت يستطيع إرسال هداياك ونجومك للآخرين. نحن نرقّي فقط الهدايا التي تؤكدها. بعد الصيد يمكنك إلغاء الخيارين.',
    wait: 'انتهيت؟ تتحدّث الصفحة تلقائيًا', practice: 'جرّب التدريب أولًا',
  },
  fa: {
    title: 'هدیه‌هایت را وصل کن', sub: 'رایگان و بدون Premium. ربات فقط هدیه‌هایت را می‌بیند.',
    almost: 'تقریباً تمام شد', almostSub: 'ربات وصل شد. اجازه بده هدیه‌هایت را ببیند.',
    copyOpen: 'کپی نام و باز کردن تنظیمات', open: 'باز کردن تنظیمات', noCopy: 'کپی نشد. نام را دستی بنویس:',
    find: '«{c}» را پیدا کن', android: 'روی {a} بزن، پایین برو و {c} را بزن.', iphone: 'پایین برو و {c} را بزن. پیدایش نکردی؟ {e} را در بالای صفحه بزن.',
    add: 'ربات را اضافه کن', addText: 'نام را بچسبان. {o} را انتخاب کن و فقط {b} را علامت بزن.',
    one: 'یک گزینه را علامت بزن', three: 'این گزینه‌ها را علامت بزن', tickText: 'روی {g} بزن تا فهرست باز شود.', leave: 'به کلید کناری دست نزن، همه را با هم روشن می‌کند.',
    allow: 'اجازهٔ ارتقا بده', allowSub: 'دو گزینهٔ دیگر، و ربات می‌تواند هدیه را به‌جای تو ارتقا دهد.',
    warn: 'تلگرام هشدار می‌دهد که ربات می‌تواند هدیه‌ها و ستاره‌هایت را به دیگران بدهد. ما فقط هدیه‌هایی را ارتقا می‌دهیم که تو تأیید کنی. بعد از شکار می‌توانی هر دو را برداری.',
    wait: 'تمام شد؟ صفحه خودش به‌روز می‌شود', practice: 'اول تمرین کن',
  },
}

const APP_BOT = '@Overwatch_Gifts_bot'

export const isIphone = () => window.Telegram?.WebApp?.platform === 'ios'

/** Тексты и названия пунктов для языка и телефона. */
export function permitText(lang, iphone = isIphone()) {
  return { ...TEXT[lang], names: { b: APP_BOT, ...NAMES[lang], ...(iphone && ON_IPHONE[lang]) }, way: TEXT[lang][iphone ? 'iphone' : 'android'] }
}

/** «Нажми {a}» → ['Нажми ', {name}, …]: названия пунктов отдельно, чтобы выделить. */
export const pieces = (text, names) => text.split(/(\{\w\})/).filter(Boolean).map(p => (/^\{\w\}$/.test(p) ? { name: names[p[1]] } : p))
