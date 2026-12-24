"""Учёт денег Vault: зачисление, повторы, вывод, нехватка, возврат при сбое."""
import pytest
from models.money import NANO
from vault.ledger import Ledger, NotEnough


@pytest.fixture
def led(tmp_path):
    return Ledger(str(tmp_path / "vault.db"))


def test_account_code_is_stable(led):
    a = led.account(1)
    assert a["code"].startswith("OW-") and len(a["code"]) == 9
    assert led.account(1)["code"] == a["code"]
    assert led.account(2)["code"] != a["code"]


def test_deposit_by_code_and_no_double_credit(led):
    code = led.account(7)["code"]
    assert led.credit_deposit("h1", code, 5 * NANO, "UQsender") == 7
    assert led.credit_deposit("h1", code, 5 * NANO, "UQsender") == 7     # тот же перевод ещё раз
    assert led.balance(7) == 5 * NANO
    assert led.seen_deposit("h1")


def test_deposit_code_case_and_spaces(led):
    code = led.account(7)["code"]
    assert led.credit_deposit("h2", f"  {code.lower()} ", NANO, "UQ") == 7
    assert led.balance(7) == NANO


def test_unknown_code_goes_to_orphans(led):
    assert led.credit_deposit("h3", "hello", 2 * NANO, "UQx") is None
    assert led.total() == 0
    assert led.orphans()[0]["amount"] == 2 * NANO
    assert led.seen_deposit("h3")


def test_withdraw_takes_payout_and_fee(led):
    code = led.account(1)["code"]
    led.credit_deposit("d", code, 10 * NANO, "UQ")
    wid = led.request_withdraw(1, 4 * NANO, NANO // 100, "UQme")
    assert led.balance(1) == 10 * NANO - 4 * NANO - NANO // 100
    w = led.next_withdraw()
    assert w["id"] == wid and w["meta"]["payout"] == 4 * NANO and w["meta"]["to"] == "UQme"


def test_withdraw_more_than_balance_refused(led):
    code = led.account(1)["code"]
    led.credit_deposit("d", code, NANO, "UQ")
    with pytest.raises(NotEnough):
        led.request_withdraw(1, NANO, 1, "UQme")     # с комиссией не хватает
    assert led.balance(1) == NANO
    assert led.next_withdraw() is None


def test_failed_withdraw_returns_money(led):
    code = led.account(1)["code"]
    led.credit_deposit("d", code, 3 * NANO, "UQ")
    wid = led.request_withdraw(1, 2 * NANO, 0, "UQme")
    led.mark(wid, "sent", seqno=5)
    assert led.in_flight()["meta"]["seqno"] == 5
    led.mark(wid, "failed", reason="expired")
    assert led.balance(1) == 3 * NANO
    assert led.in_flight() is None


def test_total_is_what_we_owe(led):
    for uid in (1, 2):
        led.credit_deposit(f"d{uid}", led.account(uid)["code"], 5 * NANO, "UQ")
    led.request_withdraw(1, NANO, 0, "UQ")
    assert led.total() == 9 * NANO


def test_same_request_makes_one_strike(led):
    """Двойное нажатие / повтор после обрыва связи: одна заявка Autobuy; номер у каждого человека свой."""
    a = led.add_strike(1, "Hoarse Horses", NANO, rid="x")
    assert led.add_strike(1, "Hoarse Horses", NANO, rid="x") == a
    assert led.add_strike(2, "Hoarse Horses", NANO, rid="x") != a
    assert led.add_strike(1, "Hoarse Horses", NANO) != led.add_strike(1, "Hoarse Horses", NANO)   # без номера — как раньше
    assert len(led.strikes(1)) == 3


def test_old_base_gets_request_numbers(tmp_path):
    """База до 24.12: колонки rid нет — добавляется сама, старые заявки целы."""
    import sqlite3
    p = str(tmp_path / "v.db")
    Ledger(p).add_strike(1, "Hoarse Horses", NANO)
    db = sqlite3.connect(p)
    db.executescript("DROP INDEX strikes_rid; ALTER TABLE strikes DROP COLUMN rid")
    db.close()
    led = Ledger(p)
    assert len(led.strikes(1)) == 1 and led.add_strike(1, "A", NANO, rid="x") == led.add_strike(1, "A", NANO, rid="x")


def test_totals_match_balance_over_whole_history(led):
    """Итоги Vault (24.12.2026): за всё время, с покупками; неудачные вывод и покупка не считаются."""
    for i in range(40):                                                   # больше, чем показывает история
        led.credit_deposit(f"d{i}", led.account(1)["code"], NANO, "UQ")
    led.request_withdraw(1, 3 * NANO, NANO // 100, "UQme")
    sid = led.add_strike(1, "Hoarse Horses", 9 * NANO, qty=3)
    ok = led.reserve_buy(sid, 1, price=5 * NANO, fee=NANO // 2, gift="A #1", lot_id="L1", market="portals")
    led.settle_buy(ok, True, gift_id="G1")
    bad = led.reserve_buy(sid, 1, price=6 * NANO, fee=NANO // 2, gift="A #2", lot_id="L2", market="portals")
    led.settle_buy(bad, False, reason="taken")
    t = led.totals(1)
    assert t == {"in": 40 * NANO, "out": 3 * NANO, "fees": NANO // 100 + NANO // 2, "bought": 5 * NANO}
    assert t["in"] - t["out"] - t["fees"] - t["bought"] == led.balance(1)
    assert led.totals(2) == {"in": 0, "out": 0, "fees": 0, "bought": 0}
