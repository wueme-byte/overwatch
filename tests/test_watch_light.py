"""Облегчённая слежка (25.12.2026) отвечает ровно то же, что полный перебор всех лотов."""
import random
from decimal import Decimal

import pytest

import live
from lotcodec import ParseMemo
from models import Marketplace
from watch_match import TOP_N, LotIndex, _base, fits, matching

MARKETS = [m.value for m in Marketplace]
WATCHES = [("model", {"under": u}) for u in (0, 1, 10, 30, None)] + [
    ("rares", {"auto": 2, "over": 60}), ("rares", {"crafted": True, "over": 900}), ("rares", {"rarity_max": 3, "over": 90})]


def _brute(w, idx):
    """Как было: каждый лот коллекции через fits()."""
    base = _base(w, idx)
    return [lot for lot in base if fits(w, lot, idx)][:TOP_N], base[0].price_ton if base else None


@pytest.mark.parametrize("seed", range(40))
def test_same_answer_as_full_scan(make_listing, seed):
    r = random.Random(seed)
    lots = [make_listing(nft_address=f"a{i}", name=f"Myth Mask #{i}", model=r.choice(["A", "B", "C", "D", "E", None]),
                         price_ton=Decimal(r.choice(["1", "5", "7", "7.0", "10", str(r.randint(3, 60))])),     # много равных цен
                         currency=r.choice(["TON"] * 9 + ["USDT"]), marketplace=r.choice(list(Marketplace)))
            for i in range(r.choice([0, 1, 3, 12, 80]))]
    idx = LotIndex(lots, {"A": "0.5%", "B": "2%", "C": "3%", "D": "Rare"})
    for tool, params in WATCHES:
        for markets in (MARKETS, ["Portals"], []):
            w = {"tool": tool, "params": params, "models": [], "backdrops": [], "markets": markets, "mode": "any", "price": None}
            assert matching(w, idx) == _brute(w, idx)


def test_visible_same_as_checking_every_lot(make_listing):
    addrs = ["EQa", "pt:Horse-1", "pt:Horse-2", "EQb"]
    lots = [make_listing(nft_address=a, price_ton=Decimal(p)) for a in addrs for p in ("5", "7.5")]
    for hidden in (set(), {"b:EQa"}, {"g:pt:Horse-1:5"}, {"s:pt:Horse-1:7.5", "b:pt:Horse-2"}, {"g:EQb:9"}):
        assert live.visible(lots, hidden) == [x for x in lots if not live.is_hidden(x, hidden)]


def test_memo_parses_only_changed_lines():
    seen = []
    memo = ParseMemo(lambda text: seen.append(text) or text.upper(), groups=2)
    assert memo.read("x", {"1": "a", "2": "b"}) == {"1": "A", "2": "B"}
    assert memo.read("x", {"1": "a", "2": "c"}) == {"1": "A", "2": "C"}
    assert memo.read("x", {"2": "c"}) == {"2": "C"}              # пропало из Redis — пропало и здесь
    assert seen == ["a", "b", "c"]
    memo.read("y", {}), memo.read("z", {}), memo.read("x", {"2": "c"})
    assert seen == ["a", "b", "c", "c"]                          # самую давнюю группу забыли
