// Тексты карточки инструмента на 7 языках (21.12.2026, макет «Инструменты: проще»).
// На каждый инструмент: [подзаголовок, одна фраза — что ловит, подпись под картинкой,
// подсказка, где настраивать (только у тех, что ставятся в Search)].
// Пишем для человека, который в подарках недавно: без «lot», «tier», «floor», где можно проще.

const T = {
  en: {
    sniper: ['Your search, watched 24/7', 'Save a search with your price. A matching gift is listed at it or cheaper — the bot sends you the link.', 'Your filters + your price → the bot sends the gift', 'In Search: pick filters → “Overwatch this search”'],
    target: ['One gift, every move', 'Follow one gift and hear about every change: price, market, sold, back on sale.', 'One gift. Every change, straight to the bot', 'In Search: hold a gift for a second'],
    model: ['Cheaper than its own model', 'A gift is listed cheaper than every other one of the same model — or on the same backdrop. Often a seller’s mistake.', 'Same model. Others from 14.6 — this one 11.6'],
    arb: ['Buy here, sell there', 'A gift is cheaper on one market than on every other — fees included. Buy it, resell for profit.', 'Cheaper here than anywhere else — after fees'],
    rares: ['Rare model, common price', 'One of the rarest models of a collection is listed almost at its cheapest price.', 'A rare model at almost the common price'],
    black: ['Black backdrop, normal price', 'A gift on Black or Onyx Black is listed well below the other black ones.', 'Onyx Black. Others from 33.1 — this one 28.0'],
    dip: ['The price falls fast', 'A collection’s cheapest price drops sharply — someone is selling off.', 'The collection’s cheapest price falls fast'],
    numbers: ['Special numbers, your price', 'A gift with a special number is listed at your price or less.', 'Special numbers: #1–100 · 777 · 1000 · 1221'],
  },
  ru: {
    sniper: ['Ваш поиск — под присмотром 24/7', 'Сохраните поиск и свою цену. Подходящий подарок выставят по ней или дешевле — бот пришлёт ссылку.', 'Ваши фильтры + ваша цена → бот присылает подарок', 'В Search: выберите фильтры → «Overwatch this search»'],
    target: ['Один подарок, каждый шаг', 'Следите за одним подарком и узнавайте обо всём: цена, маркет, продан, снова в продаже.', 'Один подарок. Каждое изменение — сразу в бот', 'В Search: зажмите подарок на секунду'],
    model: ['Дешевле своей же модели', 'Подарок выставлен дешевле всех остальных той же модели или на том же фоне. Часто это ошибка продавца.', 'Одна модель. Остальные от 14.6 — этот за 11.6'],
    arb: ['Купил здесь — продал там', 'Подарок на одном маркете дешевле, чем на всех других, с учётом комиссий. Купите и перепродайте с прибылью.', 'Здесь дешевле, чем где-либо ещё — после комиссий'],
    rares: ['Редкая модель по обычной цене', 'Одну из самых редких моделей коллекции выставили почти по самой низкой цене.', 'Редкая модель почти по цене обычной'],
    black: ['Чёрный фон по обычной цене', 'Подарок на фоне Black или Onyx Black выставлен заметно дешевле других чёрных.', 'Onyx Black. Остальные от 33.1 — этот за 28.0'],
    dip: ['Цена резко падает', 'Самая низкая цена коллекции резко падает — кто-то распродаёт.', 'Самая низкая цена коллекции быстро падает'],
    numbers: ['Особые номера по вашей цене', 'Подарок с особым номером выставлен по вашей цене или дешевле.', 'Особые номера: #1–100 · 777 · 1000 · 1221'],
  },
  uk: {
    sniper: ['Ваш пошук — під наглядом 24/7', 'Збережіть пошук і свою ціну. Підхожий подарунок виставлять за нею або дешевше — бот надішле посилання.', 'Ваші фільтри + ваша ціна → бот надсилає подарунок', 'У Search: оберіть фільтри → «Overwatch this search»'],
    target: ['Один подарунок, кожен крок', 'Стежте за одним подарунком і дізнавайтеся про все: ціна, маркет, продано, знову в продажу.', 'Один подарунок. Кожна зміна — одразу в бот', 'У Search: затисніть подарунок на секунду'],
    model: ['Дешевше за власну модель', 'Подарунок виставлено дешевше за всі інші тієї ж моделі або на тому ж фоні. Часто це помилка продавця.', 'Одна модель. Інші від 14.6 — цей за 11.6'],
    arb: ['Купив тут — продав там', 'Подарунок на одному маркеті дешевший, ніж на всіх інших, з урахуванням комісій. Купіть і перепродайте з прибутком.', 'Тут дешевше, ніж будь-де — після комісій'],
    rares: ['Рідкісна модель за звичайною ціною', 'Одну з найрідкісніших моделей колекції виставили майже за найнижчою ціною.', 'Рідкісна модель майже за ціною звичайної'],
    black: ['Чорний фон за звичайною ціною', 'Подарунок на фоні Black або Onyx Black виставлено помітно дешевше за інші чорні.', 'Onyx Black. Інші від 33.1 — цей за 28.0'],
    dip: ['Ціна різко падає', 'Найнижча ціна колекції різко падає — хтось розпродує.', 'Найнижча ціна колекції швидко падає'],
    numbers: ['Особливі номери за вашою ціною', 'Подарунок з особливим номером виставлено за вашою ціною або дешевше.', 'Особливі номери: #1–100 · 777 · 1000 · 1221'],
  },
  zh: {
    sniper: ['你的搜索，24/7 盯守', '保存搜索并设定价格。符合条件的礼物以该价或更低上架时，机器人发来链接。', '你的筛选 + 你的价格 → 机器人发来礼物', '在 Search 中选好筛选 → “Overwatch this search”'],
    target: ['一件礼物，每个动向', '盯住一件礼物，掌握所有变化：价格、市场、售出、重新上架。', '一件礼物。每次变化，直接发到机器人', '在 Search 中按住礼物一秒'],
    model: ['比同款模型更便宜', '礼物的挂价低于同模型或同背景的所有其他礼物。常常是卖家失误。', '同一模型。其他 14.6 起 — 这件 11.6'],
    arb: ['这里买，那里卖', '某个市场上的礼物比其他所有市场都便宜（已含手续费）。买入，转卖获利。', '扣除手续费后，这里最便宜'],
    rares: ['稀有模型，普通价格', '系列中最稀有的模型之一，以接近系列最低价上架。', '稀有模型，几乎是普通款的价格'],
    black: ['黑色背景，普通价格', 'Black 或 Onyx Black 背景的礼物，价格明显低于其他黑色款。', 'Onyx Black。其他 33.1 起 — 这件 28.0'],
    dip: ['价格快速下跌', '系列最低价急剧下跌——有人在抛售。', '系列最低价快速下跌'],
    numbers: ['特殊编号，你的价格', '带特殊编号的礼物以你的价格或更低上架。', '特殊编号：#1–100 · 777 · 1000 · 1221'],
  },
  tr: {
    sniper: ['Aramanız 7/24 takipte', 'Bir aramayı fiyatınızla kaydedin. Uygun hediye bu fiyata veya daha ucuza listelenince bot bağlantıyı gönderir.', 'Filtreleriniz + fiyatınız → bot hediyeyi gönderir', 'Search’te: filtreleri seçin → “Overwatch this search”'],
    target: ['Tek hediye, her hareket', 'Tek bir hediyeyi takip edin, her değişikliği öğrenin: fiyat, pazar, satıldı, yeniden satışta.', 'Tek hediye. Her değişiklik doğrudan bota', 'Search’te: hediyeye bir saniye basılı tutun'],
    model: ['Kendi modelinden ucuz', 'Bir hediye, aynı modelin veya aynı arka planın diğer tüm ilanlarından ucuza listelendi. Çoğu zaman satıcı hatası.', 'Aynı model. Diğerleri 14.6’dan — bu 11.6'],
    arb: ['Burada al, orada sat', 'Bir hediye bir pazarda, komisyonlar dahil diğer tüm pazarlardan ucuz. Alın, kârla satın.', 'Komisyonlardan sonra en ucuz burada'],
    rares: ['Nadir model, sıradan fiyat', 'Koleksiyonun en nadir modellerinden biri neredeyse en düşük fiyata listelendi.', 'Nadir model, neredeyse sıradan fiyatına'],
    black: ['Siyah arka plan, normal fiyat', 'Black veya Onyx Black arka planlı hediye, diğer siyahlardan belirgin şekilde ucuz.', 'Onyx Black. Diğerleri 33.1’den — bu 28.0'],
    dip: ['Fiyat hızla düşüyor', 'Koleksiyonun en düşük fiyatı sert düşüyor — biri elden çıkarıyor.', 'Koleksiyonun en düşük fiyatı hızla düşüyor'],
    numbers: ['Özel numaralar, sizin fiyatınız', 'Özel numaralı bir hediye sizin fiyatınıza veya daha ucuza listelendi.', 'Özel numaralar: #1–100 · 777 · 1000 · 1221'],
  },
  ar: {
    sniper: ['بحثك تحت المراقبة 24/7', 'احفظ بحثًا مع سعرك. عندما تُعرض هدية مطابقة بهذا السعر أو أقل، يرسل لك البوت الرابط.', 'فلاترك + سعرك ← البوت يرسل الهدية', 'في Search: اختر الفلاتر ← “Overwatch this search”'],
    target: ['هدية واحدة، كل تحرّك', 'تابع هدية واحدة واعرف كل تغيير: السعر، السوق، البيع، العودة للبيع.', 'هدية واحدة. كل تغيير يصل إلى البوت', 'في Search: اضغط مطولًا على الهدية ثانية'],
    model: ['أرخص من نموذجها نفسه', 'عُرضت هدية بأرخص من كل الهدايا الأخرى من النموذج نفسه أو بالخلفية نفسها. غالبًا خطأ من البائع.', 'النموذج نفسه. البقية من 14.6 — هذه 11.6'],
    arb: ['اشترِ هنا وبِع هناك', 'الهدية في سوق أرخص منها في كل الأسواق الأخرى، مع العمولات. اشترِها وأعد بيعها بربح.', 'الأرخص هنا بعد العمولات'],
    rares: ['نموذج نادر بسعر عادي', 'عُرض أحد أندر نماذج المجموعة بسعر قريب من أقل سعر فيها.', 'نموذج نادر بسعر العادي تقريبًا'],
    black: ['خلفية سوداء بسعر عادي', 'عُرضت هدية بخلفية Black أو Onyx Black بأرخص بوضوح من بقية السوداء.', 'Onyx Black. البقية من 33.1 — هذه 28.0'],
    dip: ['السعر يهبط بسرعة', 'أقل سعر في المجموعة يهبط بحدة — أحدهم يبيع بكثرة.', 'أقل سعر في المجموعة يهبط بسرعة'],
    numbers: ['أرقام مميزة بسعرك', 'عُرضت هدية برقم مميز بسعرك أو أقل.', 'أرقام مميزة: ‎#1–100 · 777 · 1000 · 1221'],
  },
  fa: {
    sniper: ['جست‌وجوی شما، ۲۴ ساعته زیر نظر', 'یک جست‌وجو را با قیمتتان ذخیره کنید. هدیهٔ مناسب با همین قیمت یا ارزان‌تر عرضه شود، ربات لینکش را می‌فرستد.', 'فیلترهای شما + قیمت شما ← ربات هدیه را می‌فرستد', 'در Search: فیلترها را انتخاب کنید ← “Overwatch this search”'],
    target: ['یک هدیه، هر حرکت', 'یک هدیه را دنبال کنید و از هر تغییر باخبر شوید: قیمت، بازار، فروش، عرضهٔ دوباره.', 'یک هدیه. هر تغییر، مستقیم به ربات', 'در Search: یک ثانیه روی هدیه نگه دارید'],
    model: ['ارزان‌تر از مدل خودش', 'هدیه‌ای ارزان‌تر از همهٔ هدیه‌های دیگرِ همان مدل یا همان پس‌زمینه عرضه شده. اغلب اشتباه فروشنده است.', 'همان مدل. بقیه از 14.6 — این یکی 11.6'],
    arb: ['این‌جا بخر، آن‌جا بفروش', 'هدیه در یک بازار، با احتساب کارمزد، از همهٔ بازارهای دیگر ارزان‌تر است. بخرید و با سود بفروشید.', 'پس از کارمزد، این‌جا از همه ارزان‌تر'],
    rares: ['مدل کمیاب، قیمت معمولی', 'یکی از کمیاب‌ترین مدل‌های مجموعه تقریباً با کمترین قیمت مجموعه عرضه شده.', 'مدل کمیاب تقریباً به قیمت معمولی'],
    black: ['پس‌زمینهٔ سیاه، قیمت معمولی', 'هدیه‌ای با پس‌زمینهٔ Black یا Onyx Black خیلی ارزان‌تر از بقیهٔ سیاه‌ها عرضه شده.', 'Onyx Black. بقیه از 33.1 — این یکی 28.0'],
    dip: ['قیمت سریع می‌ریزد', 'کمترین قیمت مجموعه به‌شدت پایین می‌آید — کسی دارد می‌فروشد.', 'کمترین قیمت مجموعه سریع پایین می‌آید'],
    numbers: ['شماره‌های خاص، با قیمت شما', 'هدیه‌ای با شمارهٔ خاص با قیمت شما یا ارزان‌تر عرضه شده.', 'شماره‌های خاص: ‎#1–100 · 777 · 1000 · 1221'],
  },
}

// кнопки и подписи карточки
export const UI = {
  en: { configure: 'Set up', search: 'Set up in Search ›', off: 'Turn off', another: '+ Add another', bot: 'THE BOT WILL SEND', on: 'ON' },
  ru: { configure: 'Настроить', search: 'Настроить в Search ›', off: 'Выключить', another: '+ Добавить ещё', bot: 'БОТ ПРИШЛЁТ', on: 'ВКЛ' },
  uk: { configure: 'Налаштувати', search: 'Налаштувати в Search ›', off: 'Вимкнути', another: '+ Додати ще', bot: 'БОТ НАДІШЛЕ', on: 'УВІМК' },
  zh: { configure: '设置', search: '在 Search 中设置 ›', off: '关闭', another: '+ 再添加一个', bot: '机器人会发来', on: '已开启' },
  tr: { configure: 'Ayarla', search: 'Search’te ayarla ›', off: 'Kapat', another: '+ Bir tane daha ekle', bot: 'BOT ŞUNU GÖNDERİR', on: 'AÇIK' },
  ar: { configure: 'إعداد', search: 'الإعداد في Search ›', off: 'إيقاف', another: '+ أضف آخر', bot: 'سيرسل البوت', on: 'يعمل' },
  fa: { configure: 'تنظیم', search: 'تنظیم در Search ›', off: 'خاموش کردن', another: '+ یکی دیگر اضافه کنید', bot: 'ربات می‌فرستد', on: 'روشن' },
}

/** Тексты карточки инструмента id на языке lang (нет перевода — английский). */
export function cardText(id, lang) {
  const t = T[lang]?.[id] || T.en[id]
  return { tag: t[0], about: t[1], caption: t[2], where: t[3] || '' }
}

