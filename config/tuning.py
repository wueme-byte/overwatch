"""Все «ручки» сервера в одном месте (13.12.2026, п.10 списка улучшений после аудита).

Раньше лимиты, интервалы и комиссии были разбросаны по модулям. Теперь значения по умолчанию —
здесь, с пояснениями, а поменять любое можно без правки кода: строка в .env
`OW_<ИМЯ>=значение` (например `OW_GG_BG_CAP=260`) и перезапуск контейнера. Модули берут
значения отсюда (`net.GG_BG_CAP = tuning.GG_BG_CAP` и т. п.); тесты по-прежнему подменяют
их в самих модулях.
"""
import os
from decimal import Decimal


def _num(name: str, default):
    """Значение из окружения OW_<name> того же типа, что default; нет или мусор — default."""
    raw = os.getenv(f"OW_{name}")
    if raw is None or not raw.strip():
        return default
    try:
        return type(default)(raw.strip().replace(",", "."))
    except (TypeError, ValueError, ArithmeticError):
        return default


# ── лимит GetGems: 400 запросов за 5 минут на всех (net.py) ──────────────────
GG_WINDOW = _num("GG_WINDOW", 300)            # с — окно лимита
GG_USER_CAP = _num("GG_USER_CAP", 380)        # люди: почти весь лимит
GG_WATCH_CAP = _num("GG_WATCH_CAP", 330)      # слежка останавливается здесь — людям всегда ≥ 50
# 27.12.2026: поток изменений (updates.py) — ~30 запросов за окно, но без него зеркала стареют и всё качается
# целиком. Люди выбрали весь лимит — ему остаётся своё, иначе затор сам себя раздувает
GG_STREAM_CAP = _num("GG_STREAM_CAP", 395)
# 21.12.2026: 250 → 300 (слежка 280 → 330): замер показал, что фон всё время упирался в 250, загрузка
# ждала лимит минутами, люди тратили 4–37 запросов, а GetGems ни разу за час не отказал
GG_BG_CAP = _num("GG_BG_CAP", 300)            # фон (полные загрузки, подогрев) останавливается здесь
# 24.12.2026: пока включён Autobuy на GetGems, его ленте и потоку updates нужно ~150 запросов за окно — фон и слежка уступают
GG_STRIKE_EVERY = _num("GG_STRIKE_EVERY", 4.0)     # с — опрос новых лотов для Autobuy
GG_STRIKE_RESERVE = _num("GG_STRIKE_RESERVE", 130)  # на столько ниже потолки фона и слежки в это время
# 25.12.2026: у GetGems есть и лимит на залпы: 24–30 запросов за секунду → 429, хотя за окно ушло 244 из 400. После
# паузы фона все потоки загрузки стартовали разом и ловили отказ снова, по кругу
GG_BG_PER_SEC = _num("GG_BG_PER_SEC", 5)      # фон начинает запрос, только если за секунду ушло меньше
GG_PER_SEC = _num("GG_PER_SEC", 10)           # то же для людей и слежки; Autobuy не ждёт
GG_BG_PAUSE = _num("GG_BG_PAUSE", 60)         # с — после 429 фон молчит

# ── Portals Partner API: бесплатный тариф — 1 запрос в секунду (fetchers/portals.py) ──
PT_GAP_MS = _num("PT_GAP_MS", 1050)           # мс между запросами к Portals (на все процессы)
PT_MAX_LISTINGS = _num("PT_MAX_LISTINGS", 300)  # самых дешёвых лотов коллекции с Portals (по 50 за запрос) — фон
PT_USER_LISTINGS = _num("PT_USER_LISTINGS", 100)  # …когда коллекцию ждёт человек (2 запроса); остальное — фон
PT_FEED_EVERY = _num("PT_FEED_EVERY", 2.0)    # с — опрос ленты событий Portals (~половина лимита)
PT_TRUST = _num("PT_TRUST", 20)               # с — лот из ленты моложе этого не перепроверяем перед сообщением

# ── полные загрузки и копии (orchestrator.py, refresh.py) ────────────────────
BG_LOADS = _num("BG_LOADS", 2)                # фоновых полных загрузок одновременно
REFRESH_BUDGET = _num("REFRESH_BUDGET", 110.0)  # запросов за 5 мин на обновление копий для слежек (21.12: было 70)
WARM_EVERY = _num("WARM_EVERY", 60 * 60)      # с — подогрев новых коллекций и Portfolio (21.12: было 20 мин, треть запросов)
REFRESH_MIN_EVERY = _num("REFRESH_MIN_EVERY", 60)        # с — чаще не обновляем
REFRESH_MAX_EVERY = _num("REFRESH_MAX_EVERY", 30 * 60)   # с — реже не бывает
# Fragment идёт через платный прокси: одну коллекцию спрашиваем не чаще (между — прошлый ответ).
# 22.12.2026 загрузки шли по кругу (GetGems отвечал 402) и сожгли на Fragment трафика ×8
FRAG_EVERY = _num("FRAG_EVERY", 10 * 60)      # с
FRAG_PAGES = _num("FRAG_PAGES", 5)            # страниц по 60 самых дешёвых лотов (страница ~2 КБ трафика)
GG_KEEP = _num("GG_KEEP", 24 * 3600)          # с — GetGems не отвечает: его прошлые лоты держим в копии столько
MIRROR_LAG = _num("MIRROR_LAG", 300)          # с — поток updates отстал больше: зеркалу не верим, качаем целиком
MIRROR_FRESH = _num("MIRROR_FRESH", 90)       # с — поток свежее этого: первая страница слежке нужна только для страховки
FP_BACKUP = _num("FP_BACKUP", 30)             # с — страховка: первую страницу слежка берёт и при свежем потоке, но не чаще
# 27.12.2026: 6 ч → 20 ч. Поток не потерял ни одного изменения из 3410, а сверка 53 коллекций — это 2850 запросов
MIRROR_FULL_EVERY = _num("MIRROR_FULL_EVERY", 20 * 3600)  # с — плановая полная загрузка для сверки зеркала (< mirror.TTL)
# все коллекции наготове (warm.ready_loop)
READY_EVERY = _num("READY_EVERY", 5 * 3600)   # с — копия старше: обновить (раньше, чем истечёт, STALE_TTL = 6 ч)
READY_BELOW = _num("READY_BELOW", 150)        # …только пока за окно ушло меньше запросов к GetGems
COLD_PER_IP = _num("COLD_PER_IP", 10)         # новых (не загруженных) коллекций на адрес…
COLD_WINDOW = _num("COLD_WINDOW", 300)        # …за столько секунд (catalog.py)

# ── слежка (watcher.py, watch_lots.py) ───────────────────────────────────────
TICK = _num("TICK", 5)                        # с — как часто смотрим, каким коллекциям пора
WAKE_GAP = _num("WAKE_GAP", 2.0)              # с — по сигналу ленты одну коллекцию проверяем не чаще (1 ядро)
SLOW_EVERY = _num("SLOW_EVERY", 30)           # с — обычная коллекция
FAST_EVERY = _num("FAST_EVERY", 10)           # с — коллекция быстрого инструмента
FP_PER_5MIN = _num("FP_PER_5MIN", 120)        # запросов первой страницы за 5 мин на все коллекции
VERIFY_PER_MIN = _num("VERIFY_PER_MIN", 20)   # проверок лотов перед сообщением в минуту
DETAILS_PER_MIN = _num("DETAILS_PER_MIN", 10)  # дозапросов новых лотов из ленты в минуту
COLLECTION_TIMEOUT = _num("COLLECTION_TIMEOUT", 25)  # с на одну коллекцию за проход
WATCH_PATIENCE = _num("WATCH_PATIENCE", 2.0)  # с — слежка ждёт место в лимите GetGems не дольше, иначе без него
TG_LIVE_EVERY = _num("TG_LIVE_EVERY", 20)     # с — открытую на экране коллекцию смотрим на маркете Telegram (tgfeed.py)
TG_SALES_GAP = _num("TG_SALES_GAP", 10.0)     # с — между вопросами «продан ли пропавший лот» (tgsales.py)
TG_LIVE_GAP = _num("TG_LIVE_GAP", 5.0)        # с — между разными коллекциями: аккаунт один
TG_FRESH = _num("TG_FRESH", 300)              # с — лот маркета Telegram пишем, только если ответ свежее
UPDATES_EVERY = _num("UPDATES_EVERY", 10)     # с — опрос потока изменений GetGems (updates.py)
EVENTS_EVERY = _num("EVENTS_EVERY", 15)       # с — опрос ленты событий GetGems

# ── сообщения (alert_send.py, watcher.py, floor_drop.py) ─────────────────────
MAX_PER_WATCH_HOUR = _num("MAX_PER_WATCH_HOUR", 10)   # сообщений в час на одну слежку
MAX_PER_USER_HOUR = _num("MAX_PER_USER_HOUR", 30)     # сообщений в час на человека
MAX_SINGLE = _num("MAX_SINGLE", 3)            # больше подходящих за раз — одна сводка
LOT_COOLDOWN = _num("LOT_COOLDOWN", 600)      # с — повтор по тому же лоту не раньше
SAME_GIFT = _num("SAME_GIFT", 48 * 3600)      # с — о том же подарке с другого маркета снова пишем, только если он дешевле
CHAT_GAP = _num("CHAT_GAP", 1.0)              # с — пауза между сообщениями одному человеку
DIP_REPEAT = _num("DIP_REPEAT", 6 * 3600)     # с — Floor drop не повторяет тот же провал раньше

# ── переходы к покупке (clicks.py) ────────────────────────────────────────────
PUBLIC_API_URL = os.getenv("OW_PUBLIC_API_URL") or "https://api.overwatchgifts.help"   # адрес API снаружи
# 1 — кнопка «Открыть лот» во всех уведомлениях ведёт через наш сервер (считаем переходы);
# 0 — только у владельца (ADMIN_CHAT_ID), пока не проверено на телефоне, что переход не мешает
CLICKS_ALL = _num("CLICKS_ALL", 0)

# ── правила инструментов (watch_match.py) ────────────────────────────────────
RARE_MAX_PCT = _num("RARE_MAX_PCT", 3.0)      # Rares: «редкая» модель — реже стольких %
RARE_UNDER = _num("RARE_UNDER", Decimal("0.20"))   # Rares: дешевле других лотов своей модели хотя бы на
MODEL_MIN_LOTS = _num("MODEL_MIN_LOTS", 3)    # Under model: лотов модели в продаже не меньше
BLACK_MIN_LOTS = _num("BLACK_MIN_LOTS", 3)    # Black hunter: других лотов на том же фоне не меньше
SMALL_NUMBERS = _num("SMALL_NUMBERS", 1000)   # Numbers: «#1–#100» только если есть номера больше

# ── история продаж и проверка находок (sales.py, sales_past.py, usual.py) ───
SALES_KEEP_DAYS = _num("SALES_KEEP_DAYS", 90)  # сколько дней храним продажи
GG_PAST_DAYS = _num("GG_PAST_DAYS", 30)      # за сколько дней взять прошлые продажи GetGems (sales_gg_past.py)
GG_PAST_BELOW = _num("GG_PAST_BELOW", 200)   # …только пока за окно ушло меньше запросов к GetGems
GG_PAST_EVERY = _num("GG_PAST_EVERY", 10.0)  # с — между страницами (по 2 запроса)
SALES_MIN = _num("SALES_MIN", 3)              # разных проданных подарков модели, чтобы верить цене
BAD_OVER = _num("BAD_OVER", Decimal("0.20"))  # лот дороже обычной цены на столько — явно плохой, не присылаем
SALES_WAIT = _num("SALES_WAIT", 5.0)          # с — столько ждём прошлые продажи с Portals, дальше без них

# ── комиссии маркетов: сколько продавец получает с видимой цены (Arbitrage) ──
FEE_GETGEMS = _num("FEE_GETGEMS", Decimal("0.98"))        # 2 % удерживает GetGems
FEE_MRKT = _num("FEE_MRKT", 1 / Decimal("1.02"))          # MRKT прибавляет 2 % к цене покупателя
AUTOBUY_MAX_OVER = _num("AUTOBUY_MAX_OVER", Decimal("2"))   # Autobuy: не дороже стольких цен самого дешёвого такого же (strike/fair.py)
FEE_PORTALS = _num("FEE_PORTALS", Decimal("0.98"))        # 2 % удерживает Portals
FEE_TELEGRAM = _num("FEE_TELEGRAM", Decimal("0.90"))      # маркет Telegram — 10 %
