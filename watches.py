"""Слежки «Следить» (Equipment, 11.12.2026): сохранённый поиск + условие по цене.

Человек на экране коллекции выбрал модели и фон и нажал «Watch this search» — сюда
записывается правило. Наблюдатель (watcher.py) раз в 30 с проверяет коллекции, за
которыми кто-то следит, и бот пишет в чат, когда появляется подходящий лот.

Режимы (mode):
  cheaper — дешевле, чем был самый дешёвый подходящий лот в момент нажатия (price);
            подходящих тогда не было — как any;
  price   — не дороже цены, которую человек ввёл сам (price);
  any     — любой новый подходящий лот, по любой цене.

Хранится в SQLite (data/watches.db): API пишет, бот меняет по кнопкам «Пауза»/«Стоп»
(папка data подключена к обоим, docker-compose.yml). Не больше MAX_PER_USER на человека.

12.12 (чек-лист уведомлений, шаги 2–5): здесь же память слежки — какие лоты она видела и о
каких писала (watch_lots; раньше в Redis, откуда её могло вытеснить → залп старых лотов),
и журнал отправленных сообщений (watch_msgs) для потолка сообщений в час.

Шаги 7–10: слежка — это любой серверный инструмент (tool): sniper — сохранённый поиск,
model — Model floor, black — Black hunter; его настройки — params (JSON). lang — язык
сообщений. week_min — самое дешёвое подходящее за неделю (для недельного отчёта),
watch_hits — история срабатываний (Equipment → «Recent hits»).
"""
import json
import os
import sqlite3
import time
from contextlib import suppress

import markets

DB_PATH = os.getenv("WATCHES_DB", "/data/watches.db")
MAX_PER_USER = 5      # слежек на человека (13.12.2026: меньше, но каждая — быстро и точно)
OWNER_MAX = 10        # 19.12.2026: владельцу (ADMIN_CHAT_ID) — 10 мест, остальным MAX_PER_USER
OWNER_ID = int(os.getenv("ADMIN_CHAT_ID") or 0)
FLOOR_KEEP = 86400    # историю флора храним сутки (самое длинное окно Floor drop)
DEDUP_SECONDS = 120   # одинаковая слежка в течение 2 минут — повтор нажатия, а не новая
MODES = ("cheaper", "price", "any", "tool")   # tool — Model floor / Black hunter: условие в params
TOOLS = ("sniper", "model", "black", "rares", "numbers", "dip", "arb", "target")   # target — 14.12, один подарок (target.py)
MARKETS = markets.NAMES

SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    collection   TEXT    NOT NULL,
    models       TEXT    NOT NULL,   -- JSON-список, пустой = любые
    backdrops    TEXT    NOT NULL,   -- JSON-список, пустой = любые
    markets      TEXT    NOT NULL,   -- JSON-список маркетов
    mode         TEXT    NOT NULL,
    price        REAL,               -- порог в TON (cheaper/price); NULL — без порога
    active       INTEGER NOT NULL DEFAULT 1,
    paused_until REAL    NOT NULL DEFAULT 0,
    blocked      INTEGER NOT NULL DEFAULT 0,  -- бот не может написать (нет разрешения / заблокировали)
    hits         INTEGER NOT NULL DEFAULT 0,
    last_hit     REAL,
    created      REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS watches_user ON watches(user_id);
-- что слежка уже видела (seen_*) и о чём писала (sent_*), по лоту
CREATE TABLE IF NOT EXISTS watch_lots (
    watch_id   INTEGER NOT NULL,
    addr       TEXT    NOT NULL,
    seen_price REAL,
    seen_at    REAL    NOT NULL,
    sent_price REAL,
    sent_at    REAL,
    PRIMARY KEY (watch_id, addr)
);
-- срабатывания — история в Equipment и недельный отчёт
CREATE TABLE IF NOT EXISTS watch_hits (
    watch_id INTEGER NOT NULL, user_id INTEGER NOT NULL, t REAL NOT NULL,
    name TEXT, price REAL, market TEXT, url TEXT
);
CREATE INDEX IF NOT EXISTS watch_hits_user ON watch_hits(user_id, t);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
-- настройки человека (14.12, шаг 10): тихие часы по его времени (quiet.py)
CREATE TABLE IF NOT EXISTS user_prefs (
    user_id   INTEGER PRIMARY KEY,
    quiet_on  INTEGER NOT NULL DEFAULT 0,
    quiet_from INTEGER NOT NULL DEFAULT 23,   -- час начала тишины, по времени человека
    quiet_to  INTEGER NOT NULL DEFAULT 8,     -- час конца
    tz_min    INTEGER NOT NULL DEFAULT 0      -- его часовой пояс: минут к UTC (Киев зимой +120)
);
-- отправленные сообщения — для потолка в час
CREATE TABLE IF NOT EXISTS watch_msgs (user_id INTEGER NOT NULL, watch_id INTEGER NOT NULL, t REAL NOT NULL);
CREATE INDEX IF NOT EXISTS watch_msgs_user ON watch_msgs(user_id, t);
-- флор коллекций раз в минуту за сутки — для Floor drop (12.12: раньше жил только в памяти
-- процесса слежки и стирался при каждом перезапуске)
CREATE TABLE IF NOT EXISTS floor_points (collection TEXT NOT NULL, t REAL NOT NULL, floor REAL NOT NULL);
CREATE INDEX IF NOT EXISTS floor_points_col ON floor_points(collection, t);
"""
KEEP_LOTS = 7 * 86400      # память о лоте, которого давно не видно, — 7 дней


class LimitReached(Exception):
    """У человека уже все его места заняты (limit_for)."""


def limit_for(user_id: int) -> int:
    """Сколько слежек можно этому человеку: владельцу OWNER_MAX, остальным MAX_PER_USER."""
    return OWNER_MAX if OWNER_ID and user_id == OWNER_ID else MAX_PER_USER


def _connect(path: str | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")   # API и бот пишут из разных процессов
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(watches)")}
    for col, ddl in (("checked_at", "REAL"),            # когда проверили впервые (NULL — ещё ни разу)
                     ("tool", "TEXT NOT NULL DEFAULT 'sniper'"),
                     ("params", "TEXT NOT NULL DEFAULT '{}'"),
                     ("lang", "TEXT NOT NULL DEFAULT 'en'"),
                     ("week_min", "REAL"), ("week_min_at", "REAL")):
        if col not in cols:
            con.execute(f"ALTER TABLE watches ADD COLUMN {col} {ddl}")
    # 25.12.2026: до какого времени человек очистил «Recent hits» (clear_hits)
    if "hits_cleared" not in {r[1] for r in con.execute("PRAGMA table_info(user_prefs)")}:
        with suppress(sqlite3.OperationalError):        # второй процесс успел раньше
            con.execute("ALTER TABLE user_prefs ADD COLUMN hits_cleared REAL NOT NULL DEFAULT 0")
    # 24.12.2026: инструмент — в самой записи: слежку удалят, а сколько он принёс, останется видно
    if "tool" not in {r[1] for r in con.execute("PRAGMA table_info(watch_hits)")}:
        with suppress(sqlite3.OperationalError):        # второй процесс успел раньше
            con.execute("ALTER TABLE watch_hits ADD COLUMN tool TEXT")
            con.execute("UPDATE watch_hits SET tool = (SELECT tool FROM watches w WHERE w.id = watch_hits.watch_id)")
            con.commit()
    return con


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    for k in ("models", "backdrops", "markets", "params"):
        if k in d:
            d[k] = json.loads(d[k])
    d["active"] = bool(d["active"])
    d["blocked"] = bool(d["blocked"])
    return d


def add(user_id: int, collection: str, models: list[str], backdrops: list[str],
        markets: list[str], mode: str, price: float | None, *, path: str | None = None,
        tool: str = "sniper", params: dict | None = None, lang: str = "en") -> dict:
    if mode not in MODES:
        raise ValueError(f"mode {mode!r}")
    if tool not in TOOLS:
        raise ValueError(f"tool {tool!r}")
    models_j, backdrops_j = json.dumps(models, ensure_ascii=False), json.dumps(backdrops, ensure_ascii=False)
    markets_j, params_j = json.dumps(markets), json.dumps(params or {}, ensure_ascii=False)
    now = time.time()
    with _connect(path) as con:
        # Повтор той же слежки за последние DEDUP_SECONDS — та же слежка, а не вторая (12.12: сервер
        # думал дольше, чем ждало приложение, человек нажал ещё раз — и получил две одинаковые)
        same = con.execute(
            "SELECT * FROM watches WHERE user_id = ? AND collection = ? AND models = ? AND backdrops = ?"
            " AND markets = ? AND mode = ? AND price IS ? AND tool = ? AND params = ? AND created > ?"
            " ORDER BY id DESC LIMIT 1",
            (user_id, collection, models_j, backdrops_j, markets_j, mode, price, tool, params_j,
             now - DEDUP_SECONDS)).fetchone()
        if same:
            return _row(same)
        n = con.execute("SELECT COUNT(*) FROM watches WHERE user_id = ?", (user_id,)).fetchone()[0]
        if n >= limit_for(user_id):
            raise LimitReached
        cur = con.execute(
            "INSERT INTO watches (user_id, collection, models, backdrops, markets, mode, price, created,"
            " tool, params, lang) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, collection, models_j, backdrops_j, markets_j, mode, price, now, tool, params_j, lang))
        # новое разрешение на сообщения могло появиться — пробуем писать снова
        con.execute("UPDATE watches SET blocked = 0 WHERE user_id = ?", (user_id,))
        return _row(con.execute("SELECT * FROM watches WHERE id = ?", (cur.lastrowid,)).fetchone())


def of_user(user_id: int, path: str | None = None) -> list[dict]:
    with _connect(path) as con:
        rows = con.execute("SELECT * FROM watches WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
    return [_row(r) for r in rows]


def get(watch_id: int, path: str | None = None) -> dict | None:
    with _connect(path) as con:
        r = con.execute("SELECT * FROM watches WHERE id = ?", (watch_id,)).fetchone()
    return _row(r) if r else None


def set_active(watch_id: int, user_id: int, active: bool, path: str | None = None) -> bool:
    """Глаз: открыт — следит, закрыт — выключен. Включение снимает и паузу."""
    with _connect(path) as con:
        cur = con.execute("UPDATE watches SET active = ?, paused_until = 0 WHERE id = ? AND user_id = ?",
                          (int(active), watch_id, user_id))
        return cur.rowcount > 0


def update(watch_id: int, user_id: int, *, collection: str, models: list[str], backdrops: list[str],
           markets: list[str], params: dict, path: str | None = None) -> dict | None:
    """Новые настройки той же слежки (14.12.2026, «EDIT» в карточке инструмента): раньше «Change
    settings» создавал вторую слежку. Другая коллекция — память о лотах старой больше не нужна.
    None — нет такой слежки у этого человека."""
    with _connect(path) as con:
        old = con.execute("SELECT collection FROM watches WHERE id = ? AND user_id = ?", (watch_id, user_id)).fetchone()
        if not old:
            return None
        con.execute("UPDATE watches SET collection = ?, models = ?, backdrops = ?, markets = ?, params = ? WHERE id = ?",
                    (collection, json.dumps(models, ensure_ascii=False), json.dumps(backdrops, ensure_ascii=False),
                     json.dumps(markets), json.dumps(params, ensure_ascii=False), watch_id))
        if old["collection"] != collection:
            con.execute("DELETE FROM watch_lots WHERE watch_id = ?", (watch_id,))
            con.execute("DELETE FROM meta WHERE key IN (?, ?)", (f"dip:{watch_id}", f"target:{watch_id}"))
        return _row(con.execute("SELECT * FROM watches WHERE id = ?", (watch_id,)).fetchone())


def set_tool_active(user_id: int, tool: str, active: bool, path: str | None = None) -> int:
    """Все слежки человека с этим инструментом — включить / выключить. → сколько изменено."""
    with _connect(path) as con:
        cur = con.execute("UPDATE watches SET active = ?, paused_until = 0 WHERE user_id = ? AND tool = ?",
                          (int(active), user_id, tool))
        return cur.rowcount


def pause(watch_id: int, user_id: int, until: float, path: str | None = None) -> bool:
    with _connect(path) as con:
        cur = con.execute("UPDATE watches SET paused_until = ? WHERE id = ? AND user_id = ?",
                          (until, watch_id, user_id))
        return cur.rowcount > 0


def delete(watch_id: int, user_id: int, path: str | None = None) -> bool:
    with _connect(path) as con:
        cur = con.execute("DELETE FROM watches WHERE id = ? AND user_id = ?", (watch_id, user_id))
        if cur.rowcount:
            con.execute("DELETE FROM watch_lots WHERE watch_id = ?", (watch_id,))
            # память Floor drop и TARGET о слежке (meta) — тоже больше не нужна
            con.execute("DELETE FROM meta WHERE key IN (?, ?)", (f"dip:{watch_id}", f"target:{watch_id}"))
        return cur.rowcount > 0


def running(now: float | None = None, path: str | None = None) -> list[dict]:
    """Слежки, которые сейчас надо проверять: включены, не на паузе, боту есть куда писать."""
    now = now or time.time()
    with _connect(path) as con:
        rows = con.execute(
            "SELECT * FROM watches WHERE active = 1 AND blocked = 0 AND paused_until <= ?", (now,)).fetchall()
    return [_row(r) for r in rows]


def overview(now: float | None = None, path: str | None = None) -> dict:
    """Все слежки (overwatches) разом — для «Пульта» (15.12.2026): сколько работает, выключено, на паузе,
    у скольких людей, по инструментам (работающие) и у скольких людей все MAX_PER_USER мест заняты."""
    now = now or time.time()
    with _connect(path) as con:
        rows = con.execute("SELECT user_id, tool, active, blocked, paused_until FROM watches").fetchall()
    out = {"total": len(rows), "running": 0, "off": 0, "paused": 0, "blocked": 0, "by_tool": {},
           "people": len({r[0] for r in rows}), "people_running": 0, "full": 0, "limit": MAX_PER_USER}
    running_people, per_user = set(), {}
    for user_id, tool, active, blocked, paused_until in rows:
        per_user[user_id] = per_user.get(user_id, 0) + 1
        if blocked:
            out["blocked"] += 1
        elif not active:
            out["off"] += 1
        elif paused_until > now:
            out["paused"] += 1
        else:
            out["running"] += 1
            running_people.add(user_id)
            t = tool or "sniper"
            out["by_tool"][t] = out["by_tool"].get(t, 0) + 1
    out["people_running"] = len(running_people)
    out["full"] = sum(1 for u, n in per_user.items() if n >= limit_for(u))
    return out


def hit(watch_id: int, n: int = 1, now: float | None = None, path: str | None = None) -> None:
    with _connect(path) as con:
        con.execute("UPDATE watches SET hits = hits + ?, last_hit = ? WHERE id = ?",
                    (n, now or time.time(), watch_id))


def block_user(user_id: int, path: str | None = None) -> None:
    """Бот не может написать человеку: не проверяем его слежки, пока он не создаст новую."""
    with _connect(path) as con:
        con.execute("UPDATE watches SET blocked = 1 WHERE user_id = ?", (user_id,))


def unblock_user(user_id: int, path: str | None = None) -> None:
    """Человек снова разрешил боту писать (/start или кнопка в приложении) — слежки оживают."""
    with _connect(path) as con:
        con.execute("UPDATE watches SET blocked = 0 WHERE user_id = ?", (user_id,))


# ── память слежки: что видела и о чём писала ────────────────────────────

def lots_of(watch_id: int, path: str | None = None) -> dict[str, dict]:
    """{адрес: {seen_price, sent_price, sent_at}} — всё, что слежка помнит."""
    with _connect(path) as con:
        rows = con.execute("SELECT addr, seen_price, sent_price, sent_at FROM watch_lots WHERE watch_id = ?",
                           (watch_id,)).fetchall()
    return {r["addr"]: {"seen_price": r["seen_price"], "sent_price": r["sent_price"], "sent_at": r["sent_at"]}
            for r in rows}


def remember(watch_id: int, seen: dict[str, float], sent: dict[str, float], now: float | None = None,
             first: bool = False, path: str | None = None) -> None:
    """seen — лоты, которые слежка видела в этот проход {адрес: цена}; sent — о которых написала.
    first — это была первая проверка слежки."""
    now = now or time.time()
    with _connect(path) as con:
        con.executemany(
            "INSERT INTO watch_lots (watch_id, addr, seen_price, seen_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(watch_id, addr) DO UPDATE SET seen_price = excluded.seen_price, seen_at = excluded.seen_at",
            [(watch_id, a, p, now) for a, p in seen.items()])
        con.executemany(
            "INSERT INTO watch_lots (watch_id, addr, seen_price, seen_at, sent_price, sent_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(watch_id, addr) DO UPDATE SET seen_price = excluded.seen_price, seen_at = excluded.seen_at, "
            "sent_price = excluded.sent_price, sent_at = excluded.sent_at",
            [(watch_id, a, p, now, p, now) for a, p in sent.items()])
        if first:
            con.execute("UPDATE watches SET checked_at = ? WHERE id = ?", (now, watch_id))


def mute_lot(watch_id: int, user_id: int, addr: str, now: float | None = None, path: str | None = None) -> bool:
    """«Не интересно» под сообщением (шаг 9, 14.12.2026): об этом лоте слежка больше не пишет, даже
    если он подешевеет. Как будто о нём писали по цене 0 — дешевле уже не станет (watcher.candidates)."""
    now = now or time.time()
    with _connect(path) as con:
        if not con.execute("SELECT 1 FROM watches WHERE id = ? AND user_id = ?", (watch_id, user_id)).fetchone():
            return False
        con.execute(
            "INSERT INTO watch_lots (watch_id, addr, seen_at, sent_price, sent_at) VALUES (?, ?, ?, 0, ?) "
            "ON CONFLICT(watch_id, addr) DO UPDATE SET sent_price = 0, sent_at = excluded.sent_at",
            (watch_id, addr, now, now))
        return True


def prefs_of(user_id: int, path: str | None = None) -> dict:
    """Настройки человека; нет записи — тихие часы выключены (23–8)."""
    with _connect(path) as con:
        r = con.execute("SELECT * FROM user_prefs WHERE user_id = ?", (user_id,)).fetchone()
    return dict(r) if r else {"user_id": user_id, "quiet_on": 0, "quiet_from": 23, "quiet_to": 8, "tz_min": 0}


def set_prefs(user_id: int, quiet_on: bool, quiet_from: int, quiet_to: int, tz_min: int, path: str | None = None) -> dict:
    with _connect(path) as con:
        con.execute(
            "INSERT INTO user_prefs (user_id, quiet_on, quiet_from, quiet_to, tz_min) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET quiet_on = excluded.quiet_on, quiet_from = excluded.quiet_from, "
            "quiet_to = excluded.quiet_to, tz_min = excluded.tz_min",
            (user_id, int(quiet_on), quiet_from % 24, quiet_to % 24, max(-720, min(840, tz_min))))
    return prefs_of(user_id, path)


def quiet_users(path: str | None = None) -> list[dict]:
    """Все, у кого включены тихие часы (для утренней сводки)."""
    with _connect(path) as con:
        return [dict(r) for r in con.execute("SELECT * FROM user_prefs WHERE quiet_on = 1").fetchall()]


def hits_between(user_id: int, since: float, until: float, path: str | None = None) -> list[dict]:
    """Срабатывания человека за отрезок времени, по порядку — для утренней сводки."""
    with _connect(path) as con:
        rows = con.execute(
            "SELECT h.name, h.price, h.market, h.url, h.t, COALESCE(h.tool, w.tool) AS tool FROM watch_hits h LEFT JOIN watches w "
            "ON w.id = h.watch_id WHERE h.user_id = ? AND h.t >= ? AND h.t < ? ORDER BY h.t",
            (user_id, since, until)).fetchall()
    return [dict(r) for r in rows]


def log_message(user_id: int, watch_id: int, now: float | None = None, path: str | None = None) -> None:
    with _connect(path) as con:
        con.execute("INSERT INTO watch_msgs (user_id, watch_id, t) VALUES (?, ?, ?)", (user_id, watch_id, now or time.time()))


def messages_last_hour(user_id: int, watch_id: int, now: float | None = None, path: str | None = None) -> tuple[int, int]:
    """(сообщений этой слежки, сообщений человека всего) за последний час."""
    since = (now or time.time()) - 3600
    with _connect(path) as con:
        per_watch = con.execute("SELECT COUNT(*) FROM watch_msgs WHERE watch_id = ? AND t > ?", (watch_id, since)).fetchone()[0]
        per_user = con.execute("SELECT COUNT(*) FROM watch_msgs WHERE user_id = ? AND t > ?", (user_id, since)).fetchone()[0]
    return per_watch, per_user


def prune(now: float | None = None, path: str | None = None) -> None:
    """Забыть лоты, которых не видно 7 дней, журнал сообщений старше суток, историю старше 30 дней,
    флор старше FLOOR_KEEP, лоты для кнопок под сообщениями (meta «lot:…», шаг 9) старше 7 дней."""
    now = now or time.time()
    with _connect(path) as con:
        con.execute("DELETE FROM watch_lots WHERE seen_at < ?", (now - KEEP_LOTS,))
        con.execute("DELETE FROM watch_msgs WHERE t < ?", (now - 86400,))
        con.execute("DELETE FROM watch_hits WHERE t < ?", (now - 30 * 86400,))
        con.execute("DELETE FROM floor_points WHERE t < ?", (now - FLOOR_KEEP,))
        con.execute("DELETE FROM meta WHERE key LIKE 'lot:%' AND CAST(json_extract(value, '$.t') AS REAL) < ?",
                    (now - KEEP_LOTS,))


# ── история флора для Floor drop (12.12) ─────────────────────────────────

def floor_add(collection: str, floor: float, now: float | None = None, path: str | None = None) -> None:
    with _connect(path) as con:
        con.execute("INSERT INTO floor_points (collection, t, floor) VALUES (?, ?, ?)",
                    (collection, now or time.time(), floor))


def floors_since(since: float, path: str | None = None) -> dict[str, list[tuple[float, float]]]:
    """{коллекция: [(время, флор)] по времени} — чтобы после перезапуска слежка продолжила с того же места."""
    out: dict[str, list[tuple[float, float]]] = {}
    with _connect(path) as con:
        for r in con.execute("SELECT collection, t, floor FROM floor_points WHERE t >= ? ORDER BY t", (since,)):
            out.setdefault(r["collection"], []).append((r["t"], r["floor"]))
    return out


# ── история срабатываний и недельный отчёт (шаг 10) ──────────────────────

def log_hits(watch_id: int, user_id: int, hits: list[tuple], now: float | None = None, path: str | None = None) -> None:
    """hits — [(имя, цена, маркет, ссылка)] отправленных лотов."""
    now = now or time.time()
    with _connect(path) as con:
        con.executemany("INSERT INTO watch_hits (watch_id, user_id, t, name, price, market, url, tool) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, (SELECT tool FROM watches WHERE id = ?))",
                        [(watch_id, user_id, now, *h, watch_id) for h in hits])


def told_prices(watch_id: int, since: float, path: str | None = None) -> dict[str, float]:
    """{подарок: цена из последнего сообщения о нём} — на каком бы маркете он ни был."""
    with _connect(path) as con:
        rows = con.execute("SELECT name, price FROM watch_hits WHERE watch_id = ? AND t >= ? AND price IS NOT NULL ORDER BY t",
                           (watch_id, since)).fetchall()
    return {r["name"]: r["price"] for r in rows}


def hits_by_tool(since: float, path: str | None = None) -> dict[str, int]:
    """Сколько лотов прислал каждый инструмент (для пульта)."""
    with _connect(path) as con:
        return dict(con.execute("SELECT COALESCE(tool, '?'), COUNT(*) FROM watch_hits WHERE t >= ? GROUP BY 1", (since,)).fetchall())


def hits_of(user_id: int, limit: int = 30, path: str | None = None) -> list[dict]:
    """Последние срабатывания человека, новые первыми, с коллекцией и инструментом слежки.
    Очищенные кнопкой CLEAR (clear_hits) не показываем."""
    with _connect(path) as con:
        rows = con.execute(
            "SELECT h.watch_id, h.t, h.name, h.price, h.market, h.url, w.collection, COALESCE(h.tool, w.tool) AS tool FROM watch_hits h "
            "LEFT JOIN watches w ON w.id = h.watch_id WHERE h.user_id = ? "
            "AND h.t > COALESCE((SELECT hits_cleared FROM user_prefs WHERE user_id = ?), 0) ORDER BY h.t DESC LIMIT ?",
            (user_id, user_id, limit)).fetchall()
    return [dict(r) for r in rows]


def clear_hits(user_id: int, until: float, now: float | None = None, path: str | None = None) -> None:
    """CLEAR в «Recent hits» (25.12.2026): прячем всё, что было до until (последняя строка у человека на экране).
    Сами записи не удаляем: по ним слежка помнит, о чём уже писала (told_prices), и считаются отчёты."""
    until = min(until, now or time.time())
    with _connect(path) as con:
        con.execute("INSERT INTO user_prefs (user_id, hits_cleared) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE "
                    "SET hits_cleared = MAX(hits_cleared, excluded.hits_cleared)", (user_id, until))


def note_cheapest(watch_id: int, price: float, now: float | None = None, path: str | None = None) -> None:
    """Самое дешёвое подходящее (без условия цены) за неделю — для «ничего не подошло, самое дешёвое было…»."""
    now = now or time.time()
    with _connect(path) as con:
        con.execute(
            "UPDATE watches SET week_min = ?, week_min_at = ? WHERE id = ? AND "
            "(week_min IS NULL OR ? < week_min OR week_min_at < ?)",
            (price, now, watch_id, price, now - 7 * 86400))


def week_report(now: float | None = None, path: str | None = None) -> dict[int, list[dict]]:
    """{человек: [{collection, tool, lang, hits, week_min}]} — по всем включённым слежкам за 7 дней."""
    now = now or time.time()
    since = now - 7 * 86400
    out: dict[int, list[dict]] = {}
    with _connect(path) as con:
        rows = con.execute(
            "SELECT w.id, w.user_id, w.collection, w.tool, w.lang, w.params, w.week_min, w.week_min_at, "
            "(SELECT COUNT(*) FROM watch_hits h WHERE h.watch_id = w.id AND h.t > ?) AS hits "
            "FROM watches w WHERE w.active = 1 AND w.blocked = 0", (since,)).fetchall()
    for r in rows:
        fresh_min = r["week_min"] if (r["week_min_at"] or 0) > since else None
        out.setdefault(r["user_id"], []).append(
            {"collection": r["collection"], "tool": r["tool"], "lang": r["lang"], "hits": r["hits"], "week_min": fresh_min,
             "target": (json.loads(r["params"] or "{}") or {}).get("name") if r["tool"] == "target" else None})
    return out


def meta_get(key: str, path: str | None = None) -> str | None:
    with _connect(path) as con:
        r = con.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return r[0] if r else None


def meta_set(key: str, value: str, path: str | None = None) -> None:
    with _connect(path) as con:
        con.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value))
