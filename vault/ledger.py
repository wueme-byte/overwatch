"""Учёт денег Vault (кошелёк Overwatch, 20.12.2026) — SQLite, один писатель (контейнер cashier).

Все суммы — целые нано-GRAM (1 GRAM = 10**9), никаких float.
Баланс человека = сумма его записей, кроме неудавшихся (status='failed').

Записи (entries):
  deposit  +сумма  done                 — перевод пришёл в казну (ref = хеш транзакции, повтор невозможен)
  withdraw −(выплата+комиссия) pending → sent → done | failed
                                        — failed = деньги вернулись на баланс сами (запись не считается)
  (позже: buy / delivery для Strike)

Пополнение узнаём по комментарию к переводу — личный код человека (OW-XXXXXX).
Перевод без кода или с чужим кодом — в orphans: владелец разбирает руками.
"""
import json
import secrets
import sqlite3
import time

NANO = 10**9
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

    def set_wallet(self, uid: int, wallet: str | None) -> None:
        self.account(uid)
        self.db.execute("UPDATE accounts SET wallet=? WHERE uid=?", (wallet, uid))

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
    def request_withdraw(self, uid: int, payout: int, fee: int, to: str) -> int:
        """Списать выплату+комиссию сразу (pending). Не хватает — NotEnough. Возвращает id записи."""
        if payout <= 0 or fee < 0:
            raise ValueError("bad amount")
        cost = payout + fee
        now = time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.balance(uid) < cost:
                raise NotEnough()
            cur = self.db.execute(
                "INSERT INTO entries(uid, kind, amount, status, meta, created, updated) VALUES (?,?,?,?,?,?,?)",
                (uid, "withdraw", -cost, "pending", json.dumps({"to": to, "payout": payout, "fee": fee}), now, now))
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
