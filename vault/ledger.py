"""Учёт денег Vault (кошелёк Overwatch, 20.12.2026) — SQLite, один писатель (контейнер cashier).

Все суммы — целые нано-GRAM (1 GRAM = 10**9), никаких float.
Баланс человека = сумма его записей, кроме неудавшихся (status='failed').

Записи (entries):
  deposit  +сумма  done                 — перевод пришёл в казну (ref = хеш транзакции, повтор невозможен)
  withdraw −(выплата+комиссия) pending → sent → done | failed
                                        — failed = деньги вернулись на баланс сами (запись не считается)
  buy      −(цена+доставка)     pending → done | failed
                                        — pending остаётся, пока не ясно, купилось ли (engine.resolve)

Пополнение узнаём по комментарию к переводу — личный код человека (OW-XXXXXX).
Перевод без кода или с чужим кодом — в orphans: владелец разбирает руками.
"""
import json
import secrets
import sqlite3
import time

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # без 0/O и 1/I — чтобы не путали

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  uid INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, wallet TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, kind TEXT NOT NULL,
  amount INTEGER NOT NULL, status TEXT NOT NULL, ref TEXT UNIQUE, meta TEXT,
  created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS entries_uid ON entries(uid);
CREATE INDEX IF NOT EXISTS entries_status ON entries(kind, status);
CREATE TABLE IF NOT EXISTS orphans (
  hash TEXT PRIMARY KEY, sender TEXT, amount INTEGER NOT NULL, comment TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS strikes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, collection TEXT NOT NULL,
  models TEXT NOT NULL DEFAULT '[]', backdrops TEXT NOT NULL DEFAULT '[]', markets TEXT NOT NULL DEFAULT '["portals"]',
  max_price INTEGER NOT NULL, qty INTEGER NOT NULL DEFAULT 1, bought INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, expires REAL, under_pct REAL);
CREATE INDEX IF NOT EXISTS strikes_uid ON strikes(uid);
CREATE TABLE IF NOT EXISTS shots (
  id INTEGER PRIMARY KEY AUTOINCREMENT, strike_id INTEGER, uid INTEGER, market TEXT, lot_id TEXT, gift TEXT,
  price INTEGER, listed_at REAL, seen_at REAL, fired_at REAL, done_at REAL, result TEXT, reason TEXT);
"""


class NotEnough(Exception):
    """На балансе не хватает."""


class Ledger:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path, isolation_level=None)   # транзакции — сами, BEGIN IMMEDIATE
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")              # деньги: запись на диск до ответа
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(strikes)")}
        if "expires" not in cols:                       # база, созданная до 21.12 (срок Strike)
            self.db.execute("ALTER TABLE strikes ADD COLUMN expires REAL")
        if "under_pct" not in cols:                     # правило «на N% ниже флора» (21.12)
            self.db.execute("ALTER TABLE strikes ADD COLUMN under_pct REAL")
        if "rid" not in cols:                           # номер запроса: повтор не создаёт вторую заявку (24.12)
            self.db.execute("ALTER TABLE strikes ADD COLUMN rid TEXT")
        self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS strikes_rid ON strikes(uid, rid)")   # без номера (NULL) — не мешает
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(accounts)")}
        if "hold_until" not in cols:                    # пауза вывода после смены кошелька (24.12)
            self.db.execute("ALTER TABLE accounts ADD COLUMN hold_until REAL")
            self.db.execute("ALTER TABLE accounts ADD COLUMN safe_wallet TEXT")

    # ── счёт и код пополнения ──
    def account(self, uid: int) -> dict:
        row = self.db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()
        if row:
            return dict(row)
        while True:
            code = "OW-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            try:
                self.db.execute("INSERT INTO accounts(uid, code, created) VALUES (?,?,?)", (uid, code, time.time()))
                break
            except sqlite3.IntegrityError:
                row = self.db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone()
                if row:              # тот же человек успел параллельно
                    return dict(row)
        return dict(self.db.execute("SELECT * FROM accounts WHERE uid=?", (uid,)).fetchone())

    def set_wallet(self, uid: int, wallet: str | None, hold_s: float = 0) -> float | None:
        """Сменить кошелёк для вывода. Незнакомый кошелёк, когда уже был другой или на балансе есть
        деньги, — вывод на него откроется через hold_s: успеть заметить чужого. Возврат на прежний
        (safe_wallet) — без паузы. Возвращает, до какого времени пауза, или None."""
        a, now = self.account(uid), time.time()
        if a["wallet"] == wallet:
            return a["hold_until"]
        held = bool(a["hold_until"] and a["hold_until"] > now)
        safe = a["safe_wallet"] if held else a["wallet"] or a["safe_wallet"]
        new = bool(wallet) and wallet != safe and bool(safe or self.balance(uid) > 0)
        until = now + hold_s if new and hold_s else None
        self.db.execute("UPDATE accounts SET wallet=?, safe_wallet=?, hold_until=? WHERE uid=?", (wallet, safe, until, uid))
        return until

    def payout_wallet(self, uid: int) -> str | None:
        """Кошелёк, на который уже можно отправлять деньги и подарки; None — не подключён или на паузе."""
        a = self.account(uid)
        return None if a["hold_until"] and a["hold_until"] > time.time() else a["wallet"]

    def uid_by_code(self, code: str) -> int | None:
        row = self.db.execute("SELECT uid FROM accounts WHERE code=?", (code.strip().upper(),)).fetchone()
        return row["uid"] if row else None

    # ── баланс и история ──
    def balance(self, uid: int) -> int:
        row = self.db.execute(
            "SELECT COALESCE(SUM(amount),0) s FROM entries WHERE uid=? AND status!='failed'", (uid,)).fetchone()
        return int(row["s"])

    def total(self) -> int:
        """Сколько всего должны людям (для сверки с казной)."""
        row = self.db.execute("SELECT COALESCE(SUM(amount),0) s FROM entries WHERE status!='failed'").fetchone()
        return int(row["s"])

    def history(self, uid: int, limit: int = 30) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, kind, amount, status, meta, created FROM entries WHERE uid=? ORDER BY id DESC LIMIT ?",
            (uid, limit)).fetchall()
        return [{**dict(r), "meta": json.loads(r["meta"] or "{}")} for r in rows]

    def totals(self, uid: int) -> dict[str, int]:
        """Итоги за всё время, нано: пришло, ушло, комиссии, потрачено на подарки. Вместе сходятся с балансом:
        balance = in − out − fees − bought (неудавшееся не считается, отложенное — уже считается)."""
        t = {"in": 0, "out": 0, "fees": 0, "bought": 0}
        for r in self.db.execute(
                "SELECT kind, COALESCE(SUM(amount),0) s, COALESCE(SUM(json_extract(meta, '$.fee')),0) fee "
                "FROM entries WHERE uid=? AND status!='failed' GROUP BY kind", (uid,)):
            if r["kind"] == "deposit":
                t["in"] = int(r["s"])
                continue
            t["fees"] += int(r["fee"])
            t["out" if r["kind"] == "withdraw" else "bought"] += -int(r["s"]) - int(r["fee"])
        return t

    # ── пополнение ──
    def credit_deposit(self, tx_hash: str, comment: str, amount: int, sender: str) -> int | None:
        """Зачислить перевод в казну. Возвращает uid или None (сирота). Повтор того же хеша — без эффекта."""
        if amount <= 0:
            return None
        uid = self.uid_by_code(comment) if comment else None
        now = time.time()
        if uid is None:
            self.db.execute("INSERT OR IGNORE INTO orphans VALUES (?,?,?,?,?)", (tx_hash, sender, amount, comment, now))
            return None
        self.db.execute(
            "INSERT OR IGNORE INTO entries(uid, kind, amount, status, ref, meta, created, updated) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (uid, "deposit", amount, "done", f"dep:{tx_hash}", json.dumps({"from": sender}), now, now))
        return uid

    def seen_deposit(self, tx_hash: str) -> bool:
        return bool(self.db.execute("SELECT 1 FROM entries WHERE ref=?", (f"dep:{tx_hash}",)).fetchone()
                    or self.db.execute("SELECT 1 FROM orphans WHERE hash=?", (tx_hash,)).fetchone())

    # ── вывод ──
    def request_withdraw(self, uid: int, payout: int, fee: int, to: str, rid: str = "") -> int:
        """Списать выплату+комиссию сразу (pending). Не хватает — NotEnough. Возвращает id записи.
        rid — номер запроса из приложения: повтор того же запроса второй вывод не создаёт."""
        if payout <= 0 or fee < 0:
            raise ValueError("bad amount")
        cost = payout + fee
        now = time.time()
        ref = f"wd:{uid}:{rid}" if rid else None
        self.db.execute("BEGIN IMMEDIATE")
        try:
            old = self.db.execute("SELECT id FROM entries WHERE ref=?", (ref,)).fetchone() if ref else None
            if old:
                self.db.execute("COMMIT")
                return old["id"]
            if self.balance(uid) < cost:
                raise NotEnough()
            cur = self.db.execute(
                "INSERT INTO entries(uid, kind, amount, status, ref, meta, created, updated) VALUES (?,?,?,?,?,?,?,?)",
                (uid, "withdraw", -cost, "pending", ref, json.dumps({"to": to, "payout": payout, "fee": fee}), now, now))
            self.db.execute("COMMIT")
            return cur.lastrowid
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def next_withdraw(self) -> dict | None:
        """Самый старый вывод, который ещё не отправляли."""
        row = self.db.execute(
            "SELECT * FROM entries WHERE kind='withdraw' AND status='pending' ORDER BY id LIMIT 1").fetchone()
        return {**dict(row), "meta": json.loads(row["meta"])} if row else None

    def in_flight(self) -> dict | None:
        """Вывод, отправленный в сеть, но ещё не подтверждённый (после перезапуска — дождаться его)."""
        row = self.db.execute(
            "SELECT * FROM entries WHERE kind='withdraw' AND status='sent' ORDER BY id LIMIT 1").fetchone()
        return {**dict(row), "meta": json.loads(row["meta"])} if row else None

    def mark(self, entry_id: int, status: str, **meta) -> None:
        row = self.db.execute("SELECT meta FROM entries WHERE id=?", (entry_id,)).fetchone()
        m = {**json.loads(row["meta"] or "{}"), **meta}
        self.db.execute("UPDATE entries SET status=?, meta=?, updated=? WHERE id=?",
                        (status, json.dumps(m), time.time(), entry_id))

    # ── мелочи ──
    def get_state(self, key: str, default: str | None = None) -> str | None:
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_state(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO state VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def orphans(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM orphans ORDER BY created DESC LIMIT 50")]

    # ── Strike (21.12.2026): заявки на автовыкуп и деньги под покупку ──
    def strikes(self, uid: int | None = None, active_only: bool = False) -> list[dict]:
        q, a = "SELECT * FROM strikes", []
        cond = []
        if uid is not None:
            cond.append("uid=?")
            a.append(uid)
        if active_only:
            cond.append("active=1 AND bought<qty AND (expires IS NULL OR expires>?)")
            a.append(time.time())
        if cond:
            q += " WHERE " + " AND ".join(cond)
        rows = self.db.execute(q + " ORDER BY id", a).fetchall()
        return [{**dict(r), "models": json.loads(r["models"]), "backdrops": json.loads(r["backdrops"]),
                 "markets": json.loads(r["markets"]), "active": bool(r["active"])} for r in rows]

    def strike(self, strike_id: int) -> dict | None:
        rows = [s for s in self.strikes() if s["id"] == strike_id]
        return rows[0] if rows else None

    def add_strike(self, uid: int, collection: str, max_price: int, *, qty: int = 1,
                   models: list | None = None, backdrops: list | None = None, markets: list | None = None,
                   expires: float | None = None, under_pct: float | None = None, rid: str = "") -> int:
        """Новая заявка. rid — номер запроса из приложения: повтор того же запроса вторую не создаёт."""
        old = self.strike_by_rid(uid, rid)
        if old:
            return old
        cur = self.db.execute(
            "INSERT INTO strikes(uid, collection, models, backdrops, markets, max_price, qty, created, expires, under_pct, rid) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (uid, collection, json.dumps(models or []), json.dumps(backdrops or []),
             json.dumps(markets or ["portals"]), int(max_price), int(qty), time.time(), expires, under_pct, rid or None))
        return cur.lastrowid

    def strike_by_rid(self, uid: int, rid: str) -> int | None:
        row = self.db.execute("SELECT id FROM strikes WHERE uid=? AND rid=?", (uid, rid)).fetchone() if rid else None
        return row["id"] if row else None

    def last_shots(self, uid: int, limit: int = 10) -> list[dict]:
        rows = self.db.execute("SELECT gift, price, result, listed_at, seen_at, done_at FROM shots "
                               "WHERE uid=? AND done_at IS NOT NULL ORDER BY id DESC LIMIT ?", (uid, limit)).fetchall()
        return [dict(r) for r in rows]

    def set_strike_active(self, uid: int, strike_id: int, active: bool) -> bool:
        cur = self.db.execute("UPDATE strikes SET active=? WHERE id=? AND uid=?", (int(active), strike_id, uid))
        return cur.rowcount > 0

    def reserve_buy(self, strike_id: int, uid: int, *, price: int, fee: int, gift: str, lot_id: str, market: str) -> int:
        """Отложить с баланса цену + доставку под покупку (одной записью, pending). Strike ещё не
        выбран до конца и денег хватает — id записи; иначе NotEnough. Всё — одной транзакцией."""
        now = time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT qty, bought, active FROM strikes WHERE id=?", (strike_id,)).fetchone()
            busy = self.db.execute(
                "SELECT COUNT(*) n FROM entries WHERE kind='buy' AND status='pending' AND meta LIKE ?",
                (f'%"strike": {strike_id},%',)).fetchone()["n"]
            if not row or not row["active"] or row["bought"] + busy >= row["qty"]:
                raise NotEnough()
            if self.balance(uid) < price + fee:
                raise NotEnough()
            cur = self.db.execute(
                "INSERT INTO entries(uid, kind, amount, status, meta, created, updated) VALUES (?,?,?,?,?,?,?)",
                (uid, "buy", -(price + fee), "pending",
                 json.dumps({"strike": strike_id, "gift": gift, "lot": lot_id, "market": market,
                             "price": price, "fee": fee}), now, now))
            self.db.execute("COMMIT")
            return cur.lastrowid
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def settle_buy(self, entry_id: int, ok: bool, **meta) -> None:
        """Покупка прошла — запись done и Strike +1 куплено; нет — failed (деньги вернулись сами)."""
        e = self.db.execute("SELECT meta FROM entries WHERE id=?", (entry_id,)).fetchone()
        sid = json.loads(e["meta"])["strike"]
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.mark(entry_id, "done" if ok else "failed", **meta)
            if ok:
                self.db.execute("UPDATE strikes SET bought=bought+1 WHERE id=?", (sid,))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def open_buys(self) -> list[dict]:
        """Покупки, не доведённые до конца: исход неизвестен (pending) или куплено, но доставку
        не начинали (done без delivered) — после потерянного ответа или перезапуска кассира."""
        rows = self.db.execute("SELECT * FROM entries WHERE kind='buy' AND (status='pending' OR (status='done' "
                               "AND json_extract(meta, '$.delivered') IS NULL)) ORDER BY id").fetchall()
        return [{**dict(r), "meta": json.loads(r["meta"])} for r in rows]

    def open_shot(self, strike_id: int, lot_id: str) -> int | None:
        """Выстрел по этому лоту, у которого ещё нет итога."""
        row = self.db.execute("SELECT id FROM shots WHERE strike_id=? AND lot_id=? AND done_at IS NULL "
                              "ORDER BY id DESC LIMIT 1", (strike_id, lot_id)).fetchone()
        return row["id"] if row else None

    def shot(self, **f) -> int:
        cols = ",".join(f)
        cur = self.db.execute(f"INSERT INTO shots({cols}) VALUES ({','.join('?' * len(f))})", list(f.values()))
        return cur.lastrowid

    def shot_done(self, shot_id: int, result: str, reason: str = "") -> None:
        self.db.execute("UPDATE shots SET done_at=?, result=?, reason=? WHERE id=?", (time.time(), result, reason, shot_id))
