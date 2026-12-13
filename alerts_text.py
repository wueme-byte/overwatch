"""Тексты сообщений слежек на языке человека (12.12.2026, чек-лист уведомлений, шаг 7).

Язык берётся из Telegram (language_code) при создании слежки и хранится в ней (watches.lang);
кнопки под сообщением бот переводит по языку того, кто нажал. Нет перевода — английский.
Те же 6 языков, что во флажках карточек инструментов (frontend equipment/toolInfo.js).
"""

LANGS = ("en", "ru", "zh", "tr", "ar", "fa")

T: dict[str, dict[str, str]] = {
    "en": {
        "first_note": "Watch is on — these already match, cheapest first. From now on I send only new listings.", "rarest": "Rarest models", "card_now": "On sale now · {n}", "card_new_many": "New listings · {n}", "card_crit_sniper": "your search", "card_crit_model": "below its model floor", "card_crit_arb": "cheaper than other markets pay", "card_crit_rares": "rarest: {list}", "card_crit_black": "black backdrop, regular price", "card_crit_numbers": "special numbers up to {p} TON",
        "card_your": "below your {p} TON", "card_cheaper": "cheaper than {was} TON", "card_model": "vs model floor {floor} TON", "card_floor": "vs collection floor {floor} TON", "card_arb": "selling on {m}, after fees", "card_rare": "rarity · {pct}% vs collection floor", "card_number": "your max {p} TON", "card_new": "new listing", "card_dip": "floor in {window}",
        "arb": "Floor on {m} {floor} TON · {pct}% after fees", "rare": "{rarity} rarity", "special": "Special number #{n} · your max {p} TON", "dip_title": "Floor down {pct}% in {window}", "dip_line": "{was} → {now} TON", "w900": "15 min", "w3600": "1 hour", "w86400": "24 hours",
        "watch": "watch", "on": "on",
        "first_one": "Already for sale when you started watching",
        "first_many": "Already for sale now: {n} lots", "new_many": "{n} new lots", "more": "…and {n} more",
        "cheaper": "Cheaper than {was} ({pct}%)", "your_price": "Your price {p}", "new_listing": "New listing",
        "vs_model": "{pct}% vs model floor {floor}", "on_sale": "{n} of this model on sale",
        "vs_floor": "{pct}% vs collection floor {floor}", "checked": "price checked just now",
        "btn_open": "Open lot ↗", "btn_app": "Open in Overwatch", "btn_pause": "Pause 1 h", "btn_stop": "Stop watching",
        "paused": "Paused for 1 hour", "stopped": "Watch stopped", "again": "Watching again",
        "resume": "Resume now", "turn_on": "Turn back on", "deleted": "This watch was deleted",
        "week_title": "Your week in Overwatch", "week_hits": "{name}: {n} hits this week",
        "week_quiet": "{name}: nothing matched — the cheapest seen was {p} TON",
        "week_empty": "{name}: nothing matched this week",
    },
    "ru": {
        "first_note": "Слежка включена — это то, что подходит уже сейчас, самые дешёвые первыми. Дальше пришлю только новые лоты.", "rarest": "Самые редкие модели", "card_now": "Сейчас в продаже · {n}", "card_new_many": "Новые лоты · {n}", "card_crit_sniper": "по вашему поиску", "card_crit_model": "дешевле флора своей модели", "card_crit_arb": "дешевле, чем дают на других маркетах", "card_crit_rares": "самые редкие: {list}", "card_crit_black": "чёрный фон по обычной цене", "card_crit_numbers": "красивые номера до {p} TON",
        "card_your": "ниже вашей цены {p} TON", "card_cheaper": "дешевле {was} TON", "card_model": "к флору модели {floor} TON", "card_floor": "к флору коллекции {floor} TON", "card_arb": "продажа на {m}, после комиссий", "card_rare": "редкость · {pct}% к флору коллекции", "card_number": "ваш максимум {p} TON", "card_new": "новый лот", "card_dip": "флор за {window}",
        "arb": "Флор на {m} {floor} TON · {pct}% после комиссий", "rare": "редкость {rarity}", "special": "Особый номер #{n} · ваш максимум {p} TON", "dip_title": "Флор упал на {pct}% за {window}", "dip_line": "{was} → {now} TON", "w900": "15 мин", "w3600": "1 час", "w86400": "24 часа",
        "watch": "слежка", "on": "на",
        "first_one": "Уже был в продаже, когда вы начали следить",
        "first_many": "Уже сейчас в продаже: {n}", "new_many": "Новых лотов: {n}", "more": "…и ещё {n}",
        "cheaper": "Дешевле {was} ({pct}%)", "your_price": "Ваша цена {p}", "new_listing": "Новый лот",
        "vs_model": "{pct}% к флору модели {floor}", "on_sale": "таких в продаже: {n}",
        "vs_floor": "{pct}% к флору коллекции {floor}", "checked": "цена проверена только что",
        "btn_open": "Открыть лот ↗", "btn_app": "Открыть в Overwatch", "btn_pause": "Пауза 1 ч", "btn_stop": "Остановить",
        "paused": "Пауза на 1 час", "stopped": "Слежка остановлена", "again": "Снова слежу",
        "resume": "Продолжить", "turn_on": "Включить снова", "deleted": "Эта слежка удалена",
        "week_title": "Ваша неделя в Overwatch", "week_hits": "{name}: срабатываний за неделю — {n}",
        "week_quiet": "{name}: ничего не подошло — самое дешёвое было {p} TON",
        "week_empty": "{name}: за неделю ничего не подошло",
    },
    "zh": {
        "first_note": "监控已开启——以下是当前已符合条件的拍品，最便宜的在前。之后只发送新上架。", "rarest": "最稀有的模型",
        "arb": "{m} 地板价 {floor} TON · 扣除手续费后 {pct}%", "rare": "稀有度 {rarity}", "special": "特殊编号 #{n} · 您的上限 {p} TON", "dip_title": "地板价 {window} 内下跌 {pct}%", "dip_line": "{was} → {now} TON", "w900": "15 分钟", "w3600": "1 小时", "w86400": "24 小时",
        "watch": "监控", "on": "在",
        "first_one": "您开始监控时已在售",
        "first_many": "当前已在售：{n} 件", "new_many": "{n} 件新拍品", "more": "…还有 {n} 件",
        "cheaper": "低于 {was}（{pct}%）", "your_price": "您的价格 {p}", "new_listing": "新上架",
        "vs_model": "比模型地板价 {floor} {pct}%", "on_sale": "同模型在售 {n} 件",
        "vs_floor": "比系列地板价 {floor} {pct}%", "checked": "价格刚刚核实",
        "btn_open": "打开拍品 ↗", "btn_app": "在 Overwatch 中打开", "btn_pause": "暂停 1 小时", "btn_stop": "停止监控",
        "paused": "已暂停 1 小时", "stopped": "监控已停止", "again": "已恢复监控",
        "resume": "立即恢复", "turn_on": "重新开启", "deleted": "该监控已删除",
        "week_title": "您在 Overwatch 的一周", "week_hits": "{name}：本周触发 {n} 次",
        "week_quiet": "{name}：没有符合条件的——最低价为 {p} TON",
        "week_empty": "{name}：本周没有符合条件的拍品",
    },
    "tr": {
        "first_note": "Takip açıldı — şu an uyanlar bunlar, en ucuzlar önce. Bundan sonra sadece yeni ilanları gönderirim.", "rarest": "En nadir modeller", "card_now": "Şu an satışta · {n}", "card_new_many": "Yeni ilanlar · {n}", "card_crit_sniper": "aramanız", "card_crit_model": "model tabanının altında", "card_crit_arb": "diğer pazarların ödediğinden ucuz", "card_crit_rares": "en nadir: {list}", "card_crit_black": "siyah arka plan, normal fiyat", "card_crit_numbers": "özel numaralar {p} TON'a kadar",
        "card_your": "fiyatınız {p} TON'un altında", "card_cheaper": "{was} TON'dan ucuz", "card_model": "model tabanı {floor} TON'a göre", "card_floor": "koleksiyon tabanı {floor} TON'a göre", "card_arb": "{m} satışı, komisyon sonrası", "card_rare": "nadirlik · koleksiyon tabanına göre %{pct}", "card_number": "azami fiyatınız {p} TON", "card_new": "yeni ilan", "card_dip": "{window} içinde taban",
        "arb": "{m} tabanı {floor} TON · komisyon sonrası {pct}%", "rare": "nadirlik {rarity}", "special": "Özel numara #{n} · azami fiyatınız {p} TON", "dip_title": "Taban {window} içinde %{pct} düştü", "dip_line": "{was} → {now} TON", "w900": "15 dk", "w3600": "1 saat", "w86400": "24 saat",
        "watch": "takip", "on": "—",
        "first_one": "Takibe başladığınızda zaten satıştaydı",
        "first_many": "Şu an satışta: {n} ürün", "new_many": "{n} yeni ürün", "more": "…ve {n} tane daha",
        "cheaper": "{was} altında ({pct}%)", "your_price": "Fiyatınız {p}", "new_listing": "Yeni ilan",
        "vs_model": "model tabanına {floor} göre {pct}%", "on_sale": "bu modelden satışta {n}",
        "vs_floor": "koleksiyon tabanına {floor} göre {pct}%", "checked": "fiyat az önce kontrol edildi",
        "btn_open": "Ürünü aç ↗", "btn_app": "Overwatch'ta aç", "btn_pause": "1 saat duraklat", "btn_stop": "Takibi durdur",
        "paused": "1 saat duraklatıldı", "stopped": "Takip durduruldu", "again": "Takip yeniden açık",
        "resume": "Şimdi devam et", "turn_on": "Tekrar aç", "deleted": "Bu takip silindi",
        "week_title": "Overwatch'ta haftanız", "week_hits": "{name}: bu hafta {n} bildirim",
        "week_quiet": "{name}: uygun ürün yok — en ucuzu {p} TON idi",
        "week_empty": "{name}: bu hafta uygun ürün yok",
    },
    "ar": {
        "first_note": "تم تشغيل المراقبة — هذه تطابق الآن، الأرخص أولاً. من الآن أرسل الإعلانات الجديدة فقط.", "rarest": "أندر الطرازات",
        "arb": "الأرضية على {m} {floor} TON · {pct}% بعد العمولات", "rare": "الندرة {rarity}", "special": "رقم مميز #{n} · حدك الأقصى {p} TON", "dip_title": "انخفضت الأرضية {pct}% خلال {window}", "dip_line": "{was} → {now} TON", "w900": "15 دقيقة", "w3600": "ساعة", "w86400": "24 ساعة",
        "watch": "مراقبة", "on": "على",
        "first_one": "كانت معروضة للبيع عندما بدأت المراقبة",
        "first_many": "معروض الآن: {n}", "new_many": "{n} قطع جديدة", "more": "…و{n} أخرى",
        "cheaper": "أرخص من {was} ({pct}%)", "your_price": "سعرك {p}", "new_listing": "عرض جديد",
        "vs_model": "{pct}% مقارنة بأرضية النموذج {floor}", "on_sale": "المعروض من هذا النموذج: {n}",
        "vs_floor": "{pct}% مقارنة بأرضية المجموعة {floor}", "checked": "تم التحقق من السعر الآن",
        "btn_open": "فتح القطعة ↗", "btn_app": "فتح في Overwatch", "btn_pause": "إيقاف مؤقت ساعة", "btn_stop": "إيقاف المراقبة",
        "paused": "متوقفة لمدة ساعة", "stopped": "تم إيقاف المراقبة", "again": "المراقبة تعمل مجددًا",
        "resume": "استئناف الآن", "turn_on": "تشغيل مجددًا", "deleted": "تم حذف هذه المراقبة",
        "week_title": "أسبوعك في Overwatch", "week_hits": "{name}: {n} تنبيهات هذا الأسبوع",
        "week_quiet": "{name}: لا شيء مطابق — أرخص سعر كان {p} TON",
        "week_empty": "{name}: لا شيء مطابق هذا الأسبوع",
    },
    "fa": {
        "first_note": "پایش روشن شد — این‌ها همین حالا مطابق‌اند، ارزان‌ترین‌ها اول. از این به بعد فقط آگهی‌های جدید را می‌فرستم.", "rarest": "کمیاب‌ترین مدل‌ها",
        "arb": "کف در {m} {floor} TON · {pct}% پس از کارمزد", "rare": "کمیابی {rarity}", "special": "شماره‌ی خاص #{n} · سقف شما {p} TON", "dip_title": "کف قیمت در {window} {pct}% افت کرد", "dip_line": "{was} → {now} TON", "w900": "۱۵ دقیقه", "w3600": "۱ ساعت", "w86400": "۲۴ ساعت",
        "watch": "پایش", "on": "در",
        "first_one": "وقتی پایش را شروع کردید در فروش بود",
        "first_many": "هم‌اکنون در فروش: {n}", "new_many": "{n} آیتم جدید", "more": "…و {n} مورد دیگر",
        "cheaper": "ارزان‌تر از {was} ({pct}%)", "your_price": "قیمت شما {p}", "new_listing": "عرضه‌ی جدید",
        "vs_model": "{pct}% نسبت به کف مدل {floor}", "on_sale": "از این مدل در فروش: {n}",
        "vs_floor": "{pct}% نسبت به کف مجموعه {floor}", "checked": "قیمت همین الان بررسی شد",
        "btn_open": "باز کردن آیتم ↗", "btn_app": "باز کردن در Overwatch", "btn_pause": "توقف ۱ ساعته", "btn_stop": "توقف پایش",
        "paused": "۱ ساعت متوقف شد", "stopped": "پایش متوقف شد", "again": "پایش دوباره فعال شد",
        "resume": "ادامه", "turn_on": "روشن کردن دوباره", "deleted": "این پایش حذف شده است",
        "week_title": "هفته‌ی شما در Overwatch", "week_hits": "{name}: {n} اعلان این هفته",
        "week_quiet": "{name}: چیزی مطابق نبود — ارزان‌ترین {p} TON بود",
        "week_empty": "{name}: این هفته چیزی مطابق نبود",
    },
}


def lang_of(code: str | None) -> str:
    """Код языка Telegram ('ru', 'pt-br', None) → один из LANGS, иначе английский."""
    code = (code or "").lower()[:2]
    return code if code in LANGS else "en"


def t(lang: str | None, key: str, **kw) -> str:
    table = T.get(lang or "en") or T["en"]
    return (table.get(key) or T["en"][key]).format(**kw)
