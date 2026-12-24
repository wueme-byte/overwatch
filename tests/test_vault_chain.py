"""Казна: разбор входящих переводов toncenter и комментарий для перевода из приложения."""
import base64
from pytoniq_core import Cell
from vault.chain import comment_payload, parse_incoming, friendly, same_address, _comment

SRC = "0:000545A2492DCA6EB3EB36D83A658137FBE8523915B088DA5423BA8A295EC3CD"


def tx(**kw):
    msg = {"source": SRC, "value": "5000000000", "bounced": False,
           "message_content": {"body": comment_payload("OW-ABC234"), "decoded": None}}
    msg.update(kw.pop("msg", {}))
    t = {"hash": "H1", "lt": "100", "in_msg": msg, "description": {"aborted": False}}
    t.update(kw)
    return t


def test_payload_is_text_comment():
    s = Cell.one_from_boc(base64.b64decode(comment_payload("OW-ABC234"))).begin_parse()
    assert s.load_uint(32) == 0 and s.load_snake_string() == "OW-ABC234"


def test_incoming_reads_comment_from_body():
    p = parse_incoming(tx())
    assert p == {"hash": "H1", "lt": 100, "amount": 5_000_000_000, "sender": SRC, "comment": "OW-ABC234"}


def test_incoming_uses_decoded_comment():
    p = parse_incoming(tx(msg={"message_content": {"decoded": {"type": "text_comment", "comment": " OW-X "}}}))
    assert p["comment"] == "OW-X"


def test_not_a_deposit():
    assert parse_incoming(tx(msg={"source": None})) is None            # внешнее (наш вывод)
    assert parse_incoming(tx(msg={"bounced": True})) is None
    assert parse_incoming(tx(msg={"value": "0"})) is None
    assert parse_incoming(tx(description={"aborted": True})) is None


def test_binary_body_is_not_a_comment():
    assert _comment({"message_content": {"body": base64.b64encode(b"junk").decode()}}) == ""


def test_addresses():
    f = friendly(SRC)
    assert f.startswith("UQ") and same_address(f, SRC)
    assert not same_address(f, "garbage")


def test_treasury_from_ton_phrase_and_bip39():
    from pytoniq_core.crypto.keys import mnemonic_new
    from vault.chain import Chain
    ton = " ".join(mnemonic_new(24))
    assert Chain(ton).address == Chain(ton).address and Chain(ton).address.startswith("UQ")
    # BIP39 (12 слов, как у Tonkeeper) — другой путь, но тоже стабильный адрес W5
    bip = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
    a = Chain(bip).address
    assert a == Chain(bip.upper()).address and a.startswith("UQ") and a != Chain(ton).address


def _chain(monkeypatch, answers):
    """Chain без сети: _get отвечает по списку транзакций, как toncenter (sort, start_lt, limit)."""
    from vault.chain import Chain
    c = Chain.__new__(Chain)
    c.address = "UQme"

    async def get(path, **p):
        txs = sorted(answers, key=lambda t: int(t["lt"]), reverse=p["sort"] == "desc")
        return {"transactions": [t for t in txs if int(t["lt"]) >= p.get("start_lt", 0)][:p["limit"]]}
    c._get = get
    return c


def test_incoming_pages_oldest_first(monkeypatch):
    import asyncio
    txs = [{**tx(), "hash": f"h{i}", "lt": str(i)} for i in range(1, 251)]
    c = _chain(monkeypatch, txs)

    async def read():
        out, at = [], 0
        while True:
            page, reached = await c.incoming(at)
            if reached is None:
                return out
            out, at = out + page, reached
    got = asyncio.run(read())
    assert [p["lt"] for p in got] == list(range(1, 251))
    assert asyncio.run(c.latest_lt()) == 250


def test_only_own_outgoing_moves_the_place(monkeypatch):
    """Страница из одних наших выводов: зачислять нечего, но место сдвигается — не застреваем."""
    import asyncio
    c = _chain(monkeypatch, [{**tx(msg={"source": None}), "lt": "7"}])
    assert asyncio.run(c.incoming(0)) == ([], 7)


def test_find_outgoing_needs_exact_amount_and_address(monkeypatch):
    import asyncio
    a, b = "0:" + "11" * 32, "0:" + "22" * 32
    c = _chain(monkeypatch, [{"lt": "5", "hash": "OUT", "in_msg": {}, "out_msgs": [{"value": "100", "destination": a}]}])
    assert asyncio.run(c.find_outgoing(a, 100, 0)) == "OUT"
    assert asyncio.run(c.find_outgoing(a, 99, 0)) is None
    assert asyncio.run(c.find_outgoing(b, 100, 0)) is None
