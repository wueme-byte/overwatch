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
