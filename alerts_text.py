"""Тексты сообщений слежек на языке человека (12.12.2026, чек-лист уведомлений, шаг 7).

Язык берётся из Telegram (language_code) при создании слежки и хранится в ней (watches.lang);
кнопки под сообщением бот переводит по языку того, кто нажал. Нет перевода — английский.
Те же 6 языков, что во флажках карточек инструментов (frontend equipment/toolInfo.js).
"""

LANGS = ("en", "ru", "zh", "tr", "ar", "fa")

T: dict[str, dict[str, str]] = {
    "en": {
        "night_title": "Found overnight: {n}",
        "btn_target": "🔴 TARGET", "btn_mute": "Not interested", "muted": "OK — this lot won't come again", "targeted": "TARGET locked — I'll report every move of this gift", "target_full": "You already have 5 overwatches — remove one in Equipment", "fast": "found {n} s after listing", "gone_lot": "This lot is no longer known",
        "also": "Also matches: {list}",
        "tg_drop": "Price cut: {was} → {now} {cur} ({pct})", "tg_rise": "Price up: {was} → {now} {cur} ({pct})", "tg_move": "Moved: {a} → {b} · {now} {cur}", "tg_sold": "Sold for {p} {cur} — we keep watching it", "tg_sold_np": "Sold — we keep watching it", "tg_gone": "Taken off sale — we keep watching it", "tg_back": "Back on sale: {now} {cur} on {m} (was {was})", "tg_burned": "Burned — the target is removed", "tgc_drop": "price cut from {was} {cur}", "tgc_rise": "price up from {was} {cur}", "tgc_move": "{a} → {b}", "tgc_sold": "sold", "tgc_gone": "taken off sale", "tgc_back": "back on sale", "tgc_burned": "burned",
        "rarest": "Rarest models", "card_new_many": "New listings · {n}", "card_crit_sniper": "your search", "card_crit_model": "below its model floor", "card_crit_arb": "cheaper than other markets pay", "card_crit_rares": "rarest: {list}", "card_crit_black": "black backdrop below other blacks", "card_black": "vs other {bg} {floor} GRAM", "card_crit_numbers": "special numbers up to {p} GRAM",
        "card_your": "below your {p} GRAM", "card_cheaper": "cheaper than {was} GRAM", "card_model": "vs model floor {floor} GRAM", "card_floor": "vs collection floor {floor} GRAM", "card_arb": "selling on {m}, after fees", "card_rare": "rarity {rarity} · vs model floor {floor} GRAM", "card_number": "your max {p} GRAM", "card_new": "new listing", "card_dip": "of the floor in {window}",
        "arb": "Floor on {m} {floor} GRAM · {pct}% after fees", "rare": "{rarity} rarity", "special": "Special number #{n} · your max {p} GRAM", "dip_title": "Floor down {pct}% in {window}", "dip_line": "{was} → {now} GRAM", "w900": "15 min", "w3600": "1 hour", "w86400": "24 hours",
        "watch": "watch", "on": "on",
        "new_many": "{n} new lots", "more": "…and {n} more",
        "cheaper": "Cheaper than {was} ({pct}%)", "your_price": "Your price {p}", "new_listing": "New listing",
        "vs_model": "{pct}% vs model floor {floor}", "on_sale": "{n} of this model on sale",
        "vs_floor": "{pct}% vs collection floor {floor}", "vs_black": "{pct}% vs other {bg} {floor}", "checked": "price checked just now",
        "btn_open": "Open lot ↗", "btn_app": "Open in Overwatch", "btn_pause": "Pause 1 h", "btn_stop": "Stop watching",
        "paused": "Paused for 1 hour", "stopped": "Watch stopped", "again": "Watching again",
        "resume": "Resume now", "turn_on": "Turn back on", "deleted": "This watch was deleted",
        "week_title": "Your week in Overwatch", "week_hits": "{name}: {n} hits this week",
        "week_quiet": "{name}: nothing matched — the cheapest seen was {p} GRAM",
        "week_empty": "{name}: nothing matched this week",
    },
    "ru": {
        "night_title": "За ночь нашли: {n}",
        "btn_target": "🔴 TARGET", "btn_mute": "Не интересно", "muted": "Понял — об этом лоте больше не пишу", "targeted": "TARGET взят — сообщу о каждом движении этого подарка", "target_full": "У тебя уже 5 слежек — убери одну в Equipment", "fast": "нашли через {n} с после выставления", "gone_lot": "Этот лот уже не найти",
        "also": "Подходит и под: {list}",
        "tg_drop": "Подешевел: {was} → {now} {cur} ({pct})", "tg_rise": "Подорожал: {was} → {now} {cur} ({pct})", "tg_move": "Переехал: {a} → {b} · {now} {cur}", "tg_sold": "Продан за {p} {cur} — следим дальше", "tg_sold_np": "Продан — следим дальше", "tg_gone": "Снят с продажи — следим дальше", "tg_back": "Снова в продаже: {now} {cur} на {m} (было {was})", "tg_burned": "Сожжён — цель снята", "tgc_drop": "дешевле, чем было: {was} {cur}", "tgc_rise": "дороже, чем было: {was} {cur}", "tgc_move": "{a} → {b}", "tgc_sold": "продан", "tgc_gone": "снят с продажи", "tgc_back": "снова в продаже", "tgc_burned": "сожжён",
        "rarest": "Самые редкие модели", "card_new_many": "Новые лоты · {n}", "card_crit_sniper": "по вашему поиску", "card_crit_model": "дешевле флора своей модели", "card_crit_arb": "дешевле, чем дают на других маркетах", "card_crit_rares": "самые редкие: {list}", "card_crit_black": "чёрный фон дешевле других чёрных", "card_black": "от других {bg} {floor} GRAM", "card_crit_numbers": "красивые номера до {p} GRAM",
        "card_your": "ниже вашей цены {p} GRAM", "card_cheaper": "дешевле {was} GRAM", "card_model": "от флора модели {floor} GRAM", "card_floor": "от флора коллекции {floor} GRAM", "card_arb": "продажа на {m}, после комиссий", "card_rare": "редкость {rarity} · от флора модели {floor} GRAM", "card_number": "не выше заданной цены — {p} GRAM", "card_new": "новый лот", "card_dip": "от флора за {window}",
        "arb": "Флор на {m} {floor} GRAM · {pct}% после комиссий", "rare": "редкость {rarity}", "special": "Особый номер #{n} · не выше заданной цены — {p} GRAM", "dip_title": "Флор упал на {pct}% за {window}", "dip_line": "{was} → {now} GRAM", "w900": "15 мин", "w3600": "1 час", "w86400": "24 часа",
        "watch": "слежка", "on": "на",
        "new_many": "Новых лотов: {n}", "more": "…и ещё {n}",
        "cheaper": "Дешевле {was} ({pct}%)", "your_price": "Ваша цена {p}", "new_listing": "Новый лот",
        "vs_model": "{pct}% от флора модели {floor}", "on_sale": "таких в продаже: {n}",
        "vs_floor": "{pct}% от флора коллекции {floor}", "vs_black": "{pct}% от других {bg} {floor}", "checked": "цена проверена только что",
        "btn_open": "Открыть лот ↗", "btn_app": "Открыть в Overwatch", "btn_pause": "Пауза 1 ч", "btn_stop": "Остановить",
        "paused": "Пауза на 1 час", "stopped": "Слежка остановлена", "again": "Снова слежу",
        "resume": "Продолжить", "turn_on": "Включить снова", "deleted": "Эта слежка удалена",
        "week_title": "Ваша неделя в Overwatch", "week_hits": "{name}: срабатываний за неделю — {n}",
        "week_quiet": "{name}: ничего не подошло — самое дешёвое было {p} GRAM",
        "week_empty": "{name}: за неделю ничего не подошло",
    },
    "zh": {
        "night_title": "夜间：{n} 个发现",
        "btn_target": "🔴 TARGET", "btn_mute": "不感兴趣", "muted": "好的——不再推送此拍品", "targeted": "已锁定 TARGET——将报告这件礼物的每个动向", "target_full": "你已有 5 个监控——请在 Equipment 中删除一个", "fast": "上架后 {n} 秒发现", "gone_lot": "找不到此拍品了",
        "also": "也符合：{list}",
        "tg_drop": "降价：{was} → {now} {cur}（{pct}）", "tg_rise": "涨价：{was} → {now} {cur}（{pct}）", "tg_move": "换市场：{a} → {b} · {now} {cur}", "tg_sold": "已售出 {p} {cur} — 继续关注", "tg_sold_np": "已售出 — 继续关注", "tg_gone": "已下架 — 继续关注", "tg_back": "重新上架：{m} {now} {cur}（之前 {was}）", "tg_burned": "已销毁 — 目标已移除",
        "rarest": "最稀有的模型",
        "arb": "{m} 地板价 {floor} GRAM · 扣除手续费后 {pct}%", "rare": "稀有度 {rarity}", "special": "特殊编号 #{n} · 您的上限 {p} GRAM", "dip_title": "地板价 {window} 内下跌 {pct}%", "dip_line": "{was} → {now} GRAM", "w900": "15 分钟", "w3600": "1 小时", "w86400": "24 小时",
        "watch": "监控", "on": "在",
        "new_many": "{n} 件新拍品", "more": "…还有 {n} 件",
        "cheaper": "低于 {was}（{pct}%）", "your_price": "您的价格 {p}", "new_listing": "新上架",
        "vs_model": "比模型地板价 {floor} {pct}%", "on_sale": "同模型在售 {n} 件",
        "vs_floor": "比系列地板价 {floor} {pct}%", "vs_black": "比其他 {bg} 拍品 {floor} {pct}%", "checked": "价格刚刚核实",
        "btn_open": "打开拍品 ↗", "btn_app": "在 Overwatch 中打开", "btn_pause": "暂停 1 小时", "btn_stop": "停止监控",
        "paused": "已暂停 1 小时", "stopped": "监控已停止", "again": "已恢复监控",
        "resume": "立即恢复", "turn_on": "重新开启", "deleted": "该监控已删除",
        "week_title": "您在 Overwatch 的一周", "week_hits": "{name}：本周触发 {n} 次",
        "week_quiet": "{name}：没有符合条件的——最低价为 {p} GRAM",
        "week_empty": "{name}：本周没有符合条件的拍品",
    },
    "tr": {
        "night_title": "Gece boyunca: {n} bulgu",
        "btn_target": "🔴 TARGET", "btn_mute": "İlgilenmiyorum", "muted": "Tamam — bu lot bir daha gelmeyecek", "targeted": "TARGET kilitlendi — bu hediyenin her hareketini bildireceğim", "target_full": "Zaten 5 takibin var — Equipment’te birini kaldır", "fast": "listelendikten {n} sn sonra bulundu", "gone_lot": "Bu lot artık bulunamıyor",
        "also": "Şuna da uyuyor: {list}",
        "tg_drop": "Fiyat düştü: {was} → {now} {cur} ({pct})", "tg_rise": "Fiyat arttı: {was} → {now} {cur} ({pct})", "tg_move": "Taşındı: {a} → {b} · {now} {cur}", "tg_sold": "{p} {cur}’a satıldı — izlemeye devam", "tg_sold_np": "Satıldı — izlemeye devam", "tg_gone": "Satıştan kaldırıldı — izlemeye devam", "tg_back": "Yeniden satışta: {m} üzerinde {now} {cur} (önce {was})", "tg_burned": "Yakıldı — hedef kaldırıldı", "tgc_drop": "önce {was} {cur}", "tgc_rise": "önce {was} {cur}", "tgc_move": "{a} → {b}", "tgc_sold": "satıldı", "tgc_gone": "satıştan kaldırıldı", "tgc_back": "yeniden satışta", "tgc_burned": "yakıldı",
        "rarest": "En nadir modeller", "card_new_many": "Yeni ilanlar · {n}", "card_crit_sniper": "aramanız", "card_crit_model": "model tabanının altında", "card_crit_arb": "diğer pazarların ödediğinden ucuz", "card_crit_rares": "en nadir: {list}", "card_crit_black": "diğer siyahlardan ucuz siyah arka plan", "card_black": "diğer {bg} {floor} GRAM'a göre", "card_crit_numbers": "özel numaralar {p} GRAM'a kadar",
        "card_your": "fiyatınız {p} GRAM'un altında", "card_cheaper": "{was} GRAM'dan ucuz", "card_model": "model tabanı {floor} GRAM'a göre", "card_floor": "koleksiyon tabanı {floor} GRAM'a göre", "card_arb": "{m} satışı, komisyon sonrası", "card_rare": "nadirlik {rarity} · model tabanı {floor} GRAM'a göre", "card_number": "azami fiyatınız {p} GRAM", "card_new": "yeni ilan", "card_dip": "{window} içinde taban",
        "arb": "{m} tabanı {floor} GRAM · komisyon sonrası {pct}%", "rare": "nadirlik {rarity}", "special": "Özel numara #{n} · azami fiyatınız {p} GRAM", "dip_title": "Taban {window} içinde %{pct} düştü", "dip_line": "{was} → {now} GRAM", "w900": "15 dk", "w3600": "1 saat", "w86400": "24 saat",
        "watch": "takip", "on": "—",
        "new_many": "{n} yeni ürün", "more": "…ve {n} tane daha",
        "cheaper": "{was} altında ({pct}%)", "your_price": "Fiyatınız {p}", "new_listing": "Yeni ilan",
        "vs_model": "model tabanına {floor} göre {pct}%", "on_sale": "bu modelden satışta {n}",
        "vs_floor": "koleksiyon tabanına {floor} göre {pct}%", "vs_black": "diğer {bg} ilanlarına {floor} göre {pct}%", "checked": "fiyat az önce kontrol edildi",
        "btn_open": "Ürünü aç ↗", "btn_app": "Overwatch'ta aç", "btn_pause": "1 saat duraklat", "btn_stop": "Takibi durdur",
        "paused": "1 saat duraklatıldı", "stopped": "Takip durduruldu", "again": "Takip yeniden açık",
        "resume": "Şimdi devam et", "turn_on": "Tekrar aç", "deleted": "Bu takip silindi",
        "week_title": "Overwatch'ta haftanız", "week_hits": "{name}: bu hafta {n} bildirim",
        "week_quiet": "{name}: uygun ürün yok — en ucuzu {p} GRAM idi",
        "week_empty": "{name}: bu hafta uygun ürün yok",
    },
    "ar": {
        "night_title": "خلال الليل: {n} من الاكتشافات",
        "btn_target": "🔴 TARGET", "btn_mute": "غير مهتم", "muted": "حسنًا — لن تصلك هذه القطعة مجددًا", "targeted": "تم تثبيت TARGET — سأبلغك بكل تحرّك لهذه الهدية", "target_full": "لديك 5 مراقبات بالفعل — احذف واحدة في Equipment", "fast": "وُجدت بعد {n} ث من العرض", "gone_lot": "لم تعد هذه القطعة متاحة",
        "also": "يطابق أيضًا: {list}",
        "tg_drop": "انخفض السعر: {was} → {now} {cur} ({pct})", "tg_rise": "ارتفع السعر: {was} → {now} {cur} ({pct})", "tg_move": "انتقل: {a} → {b} · {now} {cur}", "tg_sold": "بيع بـ {p} {cur} — نواصل المتابعة", "tg_sold_np": "بيع — نواصل المتابعة", "tg_gone": "أُزيل من البيع — نواصل المتابعة", "tg_back": "عاد إلى البيع: {now} {cur} على {m} (كان {was})", "tg_burned": "احترق — أُزيل الهدف",
        "rarest": "أندر الطرازات",
        "arb": "الأرضية على {m} {floor} GRAM · {pct}% بعد العمولات", "rare": "الندرة {rarity}", "special": "رقم مميز #{n} · حدك الأقصى {p} GRAM", "dip_title": "انخفضت الأرضية {pct}% خلال {window}", "dip_line": "{was} → {now} GRAM", "w900": "15 دقيقة", "w3600": "ساعة", "w86400": "24 ساعة",
        "watch": "مراقبة", "on": "على",
        "new_many": "{n} قطع جديدة", "more": "…و{n} أخرى",
        "cheaper": "أرخص من {was} ({pct}%)", "your_price": "سعرك {p}", "new_listing": "عرض جديد",
        "vs_model": "{pct}% مقارنة بأرضية النموذج {floor}", "on_sale": "المعروض من هذا النموذج: {n}",
        "vs_floor": "{pct}% مقارنة بأرضية المجموعة {floor}", "vs_black": "{pct}% مقارنة بقطع {bg} الأخرى {floor}", "checked": "تم التحقق من السعر الآن",
        "btn_open": "فتح القطعة ↗", "btn_app": "فتح في Overwatch", "btn_pause": "إيقاف مؤقت ساعة", "btn_stop": "إيقاف المراقبة",
        "paused": "متوقفة لمدة ساعة", "stopped": "تم إيقاف المراقبة", "again": "المراقبة تعمل مجددًا",
        "resume": "استئناف الآن", "turn_on": "تشغيل مجددًا", "deleted": "تم حذف هذه المراقبة",
        "week_title": "أسبوعك في Overwatch", "week_hits": "{name}: {n} تنبيهات هذا الأسبوع",
        "week_quiet": "{name}: لا شيء مطابق — أرخص سعر كان {p} GRAM",
        "week_empty": "{name}: لا شيء مطابق هذا الأسبوع",
    },
    "fa": {
        "night_title": "در طول شب: {n} یافته",
        "btn_target": "🔴 TARGET", "btn_mute": "علاقه ندارم", "muted": "باشه — این لات دیگر ارسال نمی‌شود", "targeted": "TARGET قفل شد — هر حرکت این هدیه را گزارش می‌کنم", "target_full": "شما ۵ پایش دارید — یکی را در Equipment حذف کنید", "fast": "{n} ثانیه پس از عرضه پیدا شد", "gone_lot": "این لات دیگر پیدا نمی‌شود",
        "also": "همچنین مطابق: {list}",
        "tg_drop": "ارزان شد: {was} → {now} {cur} ({pct})", "tg_rise": "گران شد: {was} → {now} {cur} ({pct})", "tg_move": "جابه‌جا شد: {a} → {b} · {now} {cur}", "tg_sold": "به {p} {cur} فروخته شد — پیگیری ادامه دارد", "tg_sold_np": "فروخته شد — پیگیری ادامه دارد", "tg_gone": "از فروش برداشته شد — پیگیری ادامه دارد", "tg_back": "دوباره در فروش: {now} {cur} در {m} (قبلاً {was})", "tg_burned": "سوزانده شد — هدف حذف شد",
        "rarest": "کمیاب‌ترین مدل‌ها",
        "arb": "کف در {m} {floor} GRAM · {pct}% پس از کارمزد", "rare": "کمیابی {rarity}", "special": "شماره‌ی خاص #{n} · سقف شما {p} GRAM", "dip_title": "کف قیمت در {window} {pct}% افت کرد", "dip_line": "{was} → {now} GRAM", "w900": "۱۵ دقیقه", "w3600": "۱ ساعت", "w86400": "۲۴ ساعت",
        "watch": "پایش", "on": "در",
        "new_many": "{n} آیتم جدید", "more": "…و {n} مورد دیگر",
        "cheaper": "ارزان‌تر از {was} ({pct}%)", "your_price": "قیمت شما {p}", "new_listing": "عرضه‌ی جدید",
        "vs_model": "{pct}% نسبت به کف مدل {floor}", "on_sale": "از این مدل در فروش: {n}",
        "vs_floor": "{pct}% نسبت به کف مجموعه {floor}", "vs_black": "{pct}% نسبت به دیگر {bg} {floor}", "checked": "قیمت همین الان بررسی شد",
        "btn_open": "باز کردن آیتم ↗", "btn_app": "باز کردن در Overwatch", "btn_pause": "توقف ۱ ساعته", "btn_stop": "توقف پایش",
        "paused": "۱ ساعت متوقف شد", "stopped": "پایش متوقف شد", "again": "پایش دوباره فعال شد",
        "resume": "ادامه", "turn_on": "روشن کردن دوباره", "deleted": "این پایش حذف شده است",
        "week_title": "هفته‌ی شما در Overwatch", "week_hits": "{name}: {n} اعلان این هفته",
        "week_quiet": "{name}: چیزی مطابق نبود — ارزان‌ترین {p} GRAM بود",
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
