import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Settings:
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    GETGEMS_API_KEY: str = os.getenv("GETGEMS_API_KEY", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379")
    POLL_INTERVAL_SECONDS: int = int(os.getenv("POLL_INTERVAL_SECONDS", "30"))
    CACHE_TTL: int = int(os.getenv("CACHE_TTL", "600"))
    MAX_RESULTS: int = int(os.getenv("MAX_RESULTS", "20"))
    # Fragment session cookies (stel_ton_token is optional — only needed for purchases)
    FRAGMENT_STEL_SSID: str = os.getenv("FRAGMENT_STEL_SSID", "")
    FRAGMENT_STEL_DT: str = os.getenv("FRAGMENT_STEL_DT", "")
    FRAGMENT_STEL_TOKEN: str = os.getenv("FRAGMENT_STEL_TOKEN", "")
    FRAGMENT_STEL_TON_TOKEN: str = os.getenv("FRAGMENT_STEL_TON_TOKEN", "")
    FRAGMENT_PROXY: str = os.getenv("FRAGMENT_PROXY", "")
    # ежедневная сводка посетителей (bot/daily_report.py): кому слать (Telegram id владельца)
    # и в котором часу по Киеву. Пусто — сводка выключена
    ADMIN_CHAT_ID: int = int(os.getenv("ADMIN_CHAT_ID") or 0)
    REPORT_HOUR: int = int(os.getenv("REPORT_HOUR", "9"))
    # Штаб (hq.py) пока в бете: Telegram id через запятую; пусто — только владелец
    # HQ_USERS=* — штаб открыт всем, кто открыл приложение из Telegram (09.12.2026)
    HQ_OPEN: bool = (os.getenv("HQ_USERS") or "").strip() == "*"
    HQ_USERS: frozenset = frozenset(
        int(x) for x in (os.getenv("HQ_USERS") or os.getenv("ADMIN_CHAT_ID") or "").split(",")
        if x.strip() and x.strip() != "*")
    # только для локальной разработки: чей штаб показывать без Telegram (на сервере не задавать)
    HQ_DEV_USER: int = int(os.getenv("HQ_DEV_USER") or 0)
    # Технические работы (11.12.2026): MAINTENANCE=1 — приложение видят только MAINTENANCE_USERS
    # (по умолчанию владелец, ADMIN_CHAT_ID), остальным — экран «идут технические работы».
    MAINTENANCE: bool = (os.getenv("MAINTENANCE") or "").strip() in ("1", "true", "yes")
    MAINTENANCE_USERS: frozenset = frozenset(
        int(x) for x in (os.getenv("MAINTENANCE_USERS") or os.getenv("ADMIN_CHAT_ID") or "").split(",") if x.strip())
    # Слежка в своём процессе (12.12.2026, шаг 8): WATCHER_SEPARATE=1 — API её не запускает,
    # работает контейнер watcher (watch_main.py). Не задано — слежка внутри API, как раньше.
    WATCHER_SEPARATE: bool = (os.getenv("WATCHER_SEPARATE") or "").strip() in ("1", "true", "yes")
    # Откуда браузеру можно обращаться к API (13.12.2026, п.7 списка улучшений; было «*» — любой сайт).
    # Через запятую; локальная разработка (localhost / 127.0.0.1 на любом порту) разрешена всегда.
    CORS_ORIGINS: tuple[str, ...] = tuple(o.strip() for o in (os.getenv("CORS_ORIGINS")
                                          or "https://overwatchgifts.help,https://www.overwatchgifts.help").split(",")
                                          if o.strip())
    # Лента событий GetGems в теневом режиме (13.12.2026, events.py): читает и сверяет с полными
    # загрузками, ничего не меняет. Не задано — выключена.
    EVENTS_SHADOW: bool = (os.getenv("EVENTS_SHADOW") or "").strip() in ("1", "true", "yes")
    # Поток изменений GetGems в теневом режиме (24.12.2026, updates.py): только сверка. Не задано — выключен.
    UPDATES_SHADOW: bool = (os.getenv("UPDATES_SHADOW") or "").strip() in ("1", "true", "yes")
    # Зеркало GetGems (24.12.2026, mirror.py): вместо полных перекачек — одна загрузка и изменения из
    # потока updates. Нужна и процессу слежки (watcher). Не задано — качаем целиком, как раньше.
    UPDATES_LIVE: bool = (os.getenv("UPDATES_LIVE") or "").strip() in ("1", "true", "yes")
    # Vault — кошелёк Overwatch (20.12.2026, vault/). VAULT_OPEN=1 — открыт всем (вместе с Bot Buy); не задано —
    # только VAULT_USERS: Telegram id через запятую, по умолчанию владелец. Деньги трогает только контейнер cashier (VAULT_URL),
    # API лишь передаёт ему запросы с общим секретом VAULT_SECRET.
    VAULT_OPEN: bool = os.getenv("VAULT_OPEN", "").strip() == "1"
    VAULT_USERS: frozenset = frozenset(
        int(x) for x in (os.getenv("VAULT_USERS") or os.getenv("ADMIN_CHAT_ID") or "").split(",") if x.strip())
    VAULT_URL: str = os.getenv("VAULT_URL", "http://cashier:8010")
    VAULT_SECRET: str = os.getenv("VAULT_SECRET", "")
    # Number Sniper (23.12.2026, number_sniper/): отдельный бот, которого люди подключают к аккаунту.
    # Токена нет — раздела нет. С 26.12.2026 открыт всем (решение владельца; пока только репетиция);
    # NUMBER_SNIPER_OPEN=0 — снова только NUMBER_SNIPER_USERS (id через запятую, по умолчанию владелец).
    SNIPER_BOT_TOKEN: str = os.getenv("SNIPER_BOT_TOKEN", "")
    NUMBER_SNIPER_OPEN: bool = os.getenv("NUMBER_SNIPER_OPEN", "1").strip() != "0"
    NUMBER_SNIPER_USERS: frozenset = frozenset(
        int(x) for x in (os.getenv("NUMBER_SNIPER_USERS") or os.getenv("ADMIN_CHAT_ID") or "").split(",") if x.strip())
    # временно (26.12.2026): этим людям Alert показывает только что открытые подарки так, будто они у них есть
    NUMBER_SNIPER_PREVIEW: frozenset[int] = frozenset(
        int(x) for x in (os.getenv("NUMBER_SNIPER_PREVIEW") or "").split(",") if x.strip())
    # Настоящая охота (26.12.2026): тратит подарки и звёзды человека. Только этим id, по умолчанию — владелец; пусто — никому.
    NUMBER_SNIPER_LIVE: frozenset = frozenset(
        int(x) for x in os.getenv("NUMBER_SNIPER_LIVE", os.getenv("ADMIN_CHAT_ID") or "").split(",") if x.strip())
    # Лента — быстрый сигнал слежке (13.12.2026, шаг 3): события, которых ещё нет в копии,
    # слежка накладывает поверх неё (watcher._apply_events). Нужна и EVENTS_SHADOW (она читает ленту).
    EVENTS_LIVE: bool = (os.getenv("EVENTS_LIVE") or "").strip() in ("1", "true", "yes")


settings = Settings()


def get_fragment_cookies() -> dict | None:
    """Returns Fragment cookies dict if the minimum required cookies are set, else None."""
    s = settings
    if not (s.FRAGMENT_STEL_SSID and s.FRAGMENT_STEL_DT and s.FRAGMENT_STEL_TOKEN):
        return None
    cookies = {
        "stel_ssid": s.FRAGMENT_STEL_SSID,
        "stel_dt": s.FRAGMENT_STEL_DT,
        "stel_token": s.FRAGMENT_STEL_TOKEN,
    }
    if s.FRAGMENT_STEL_TON_TOKEN:
        cookies["stel_ton_token"] = s.FRAGMENT_STEL_TON_TOKEN
    return cookies
