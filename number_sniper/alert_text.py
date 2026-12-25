"""Что бот пишет по сигналу ALERT — на языке, который человек выбрал в приложении."""

LANGS = ("en", "ru", "uk", "zh", "tr", "ar", "fa")

T = {
    "en": {
        "set": "👁 Watching #{n}\n{gift}. {left} numbers to go. We will call you in time.",
        "soon": "⏳ Soon: {left} to go until #{n}\n{gift}. Keep your phone close.",
        "ready": "🟡 Get ready: {left} to go until #{n}\nOpen your {gift} in Telegram and tap Upgrade. Do not tap the price yet.",
        "now": "🟢 TAP NOW!\n#{n} is next. Upgrade your {gift}.",
        "passed": "🔴 Stop, do not tap\n#{n} is already taken.",
        "hit": "🏆 #{n} is yours!\n{gift}. You were right on time.",
        "miss": "You got #{got}\nSomeone took #{n} a moment earlier.",
    },
    "ru": {
        "set": "👁 Слежу за #{n}\n{gift}. Осталось номеров: {left}. Позову вовремя.",
        "soon": "⏳ Скоро: до #{n} осталось {left}\n{gift}. Держи телефон рядом.",
        "ready": "🟡 Приготовься: до #{n} осталось {left}\nОткрой в Telegram свой {gift} и нажми «Улучшить». Цену пока не нажимай.",
        "now": "🟢 ЖМИ СЕЙЧАС!\nСледующий номер #{n}. Улучшай {gift}.",
        "passed": "🔴 Стоп, не нажимай\n#{n} уже забрали.",
        "hit": "🏆 #{n} твой!\n{gift}. Точно вовремя.",
        "miss": "Тебе достался #{got}\n#{n} забрали на миг раньше.",
    },
    "uk": {
        "set": "👁 Стежу за #{n}\n{gift}. Залишилося номерів: {left}. Покличу вчасно.",
        "soon": "⏳ Скоро: до #{n} залишилося {left}\n{gift}. Тримай телефон поруч.",
        "ready": "🟡 Приготуйся: до #{n} залишилося {left}\nВідкрий у Telegram свій {gift} і натисни «Покращити». Ціну поки не натискай.",
        "now": "🟢 ТИСНИ ЗАРАЗ!\nНаступний номер #{n}. Покращуй {gift}.",
        "passed": "🔴 Стоп, не натискай\n#{n} уже забрали.",
        "hit": "🏆 #{n} твій!\n{gift}. Саме вчасно.",
        "miss": "Тобі дістався #{got}\n#{n} забрали на мить раніше.",
    },
    "zh": {
        "set": "👁 正在关注 #{n}\n{gift}，还差 {left} 个编号。到时会叫你。",
        "soon": "⏳ 快了：距离 #{n} 还差 {left} 个\n{gift}，请把手机放在身边。",
        "ready": "🟡 准备好：距离 #{n} 还差 {left} 个\n在 Telegram 中打开你的 {gift}，点击升级。先不要点价格。",
        "now": "🟢 现在点击！\n下一个就是 #{n}，升级你的 {gift}。",
        "passed": "🔴 停，不要点击\n#{n} 已被拿走。",
        "hit": "🏆 #{n} 是你的了！\n{gift}，时机正好。",
        "miss": "你得到了 #{got}\n#{n} 被别人抢先一步。",
    },
    "tr": {
        "set": "👁 #{n} takipte\n{gift}. Kalan numara: {left}. Zamanı gelince haber veririz.",
        "soon": "⏳ Az kaldı: #{n} için kalan {left}\n{gift}. Telefonun yanında olsun.",
        "ready": "🟡 Hazırlan: #{n} için kalan {left}\nTelegram’da {gift} hediyeni aç ve Yükselt’e dokun. Fiyata henüz dokunma.",
        "now": "🟢 ŞİMDİ DOKUN!\nSıradaki numara #{n}. {gift} hediyeni yükselt.",
        "passed": "🔴 Dur, dokunma\n#{n} alındı bile.",
        "hit": "🏆 #{n} senin!\n{gift}. Tam zamanında.",
        "miss": "Sana #{got} geldi\n#{n} bir an önce alındı.",
    },
    "ar": {
        "set": "👁 نراقب ⁨#{n}⁩\n⁨{gift}⁩. الأرقام المتبقية: {left}. سنناديك في الوقت المناسب.",
        "soon": "⏳ قريبًا: يتبقى {left} حتى ⁨#{n}⁩\n⁨{gift}⁩. أبقِ هاتفك قريبًا.",
        "ready": "🟡 استعد: يتبقى {left} حتى ⁨#{n}⁩\nافتح ⁨{gift}⁩ في Telegram واضغط ترقية. لا تضغط السعر الآن.",
        "now": "🟢 اضغط الآن!\nالرقم التالي ⁨#{n}⁩. قم بترقية ⁨{gift}⁩.",
        "passed": "🔴 توقف، لا تضغط\nتم أخذ ⁨#{n}⁩.",
        "hit": "🏆 ⁨#{n}⁩ لك!\n⁨{gift}⁩. في الوقت المناسب تمامًا.",
        "miss": "حصلت على ⁨#{got}⁩\nأخذ أحدهم ⁨#{n}⁩ قبلك بلحظة.",
    },
    "fa": {
        "set": "👁 ⁨#{n}⁩ زیر نظر است\n⁨{gift}⁩. شماره‌های باقی‌مانده: {left}. به‌موقع خبرت می‌کنیم.",
        "soon": "⏳ به‌زودی: {left} تا ⁨#{n}⁩\n⁨{gift}⁩. گوشی را کنارت نگه دار.",
        "ready": "🟡 آماده باش: {left} تا ⁨#{n}⁩\n⁨{gift}⁩ را در تلگرام باز کن و ارتقا را بزن. فعلاً روی قیمت نزن.",
        "now": "🟢 همین حالا بزن!\nشمارهٔ بعدی ⁨#{n}⁩ است. ⁨{gift}⁩ را ارتقا بده.",
        "passed": "🔴 صبر کن، نزن\n⁨#{n}⁩ گرفته شد.",
        "hit": "🏆 ⁨#{n}⁩ مال توست!\n⁨{gift}⁩. دقیقاً به‌موقع.",
        "miss": "⁨#{got}⁩ به تو رسید\nیک نفر ⁨#{n}⁩ را لحظه‌ای زودتر گرفت.",
    },
}


def text(kind: str, a: dict) -> str:
    left = a.get("left", max(0, a["number"] - 1 - a["now"]))
    return T.get(a["lang"], T["en"])[kind].format(n=a["number"], gift=a["title"], left=left, got=a.get("got", 0))
