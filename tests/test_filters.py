from decimal import Decimal
from filters import apply_filters


def test_model_multi_select_matches_any(make_listing):
    ls = [make_listing(nft_address="1", model="Red Eye"), make_listing(nft_address="2", model="Pink Cup"),
          make_listing(nft_address="3", model="Blue Sky")]
    got = apply_filters(ls, ["red eye", "Blue"])
    assert [lot.nft_address for lot in got] == ["1", "3"]


def test_price_range_and_backdrop(make_listing):
    ls = [make_listing(nft_address="1", price_ton=Decimal("3"), attributes={"Backdrop": "Black"}),
          make_listing(nft_address="2", price_ton=Decimal("9"), attributes={"Backdrop": "Black"}),
          make_listing(nft_address="3", price_ton=Decimal("4"), attributes={"Backdrop": "Ivory"})]
    got = apply_filters(ls, None, min_ton=2, max_ton=5, backdrop=["Black"])
    assert [lot.nft_address for lot in got] == ["1"]


def test_empty_filters_return_everything(make_listing):
    ls = [make_listing(nft_address=str(i)) for i in range(3)]
    assert apply_filters(ls, []) == ls


def test_exact_model_does_not_match_longer_names(make_listing):
    """Приложение: «Kitsune» — только Kitsune, без крафтовой «Mystic Kitsune»; темы — по-старому."""
    ls = [make_listing(nft_address="1", model="Kitsune"), make_listing(nft_address="2", model="Mystic Kitsune")]
    assert [lot.model for lot in apply_filters(ls, ["kitsune"], exact_model=True)] == ["Kitsune"]
    assert len(apply_filters(ls, "Kitsune")) == 2


def test_price_range_converts_usdt(make_listing):
    """Шаг 11 аудита: цена от/до — в TON; 50 USDT при курсе 2 — это 25 TON, а не 50."""
    from decimal import Decimal as D
    ton = make_listing(uid="g:1", nft_address="a1", price_ton=D("30"))
    usdt = make_listing(uid="g:2", nft_address="a2", price_ton=D("50"), currency="USDT")
    got = apply_filters([ton, usdt], None, min_ton=26, max_ton=40, ton_usd=D("2"))
    assert [lot.nft_address for lot in got] == ["a1"]
    got = apply_filters([ton, usdt], None, max_ton=26, ton_usd=D("2"))
    assert [lot.nft_address for lot in got] == ["a2"]
    assert apply_filters([usdt], None, max_ton=100) == []        # без курса USDT в диапазон не берём


def test_no_conditions_returns_same_list(make_listing):
    ls = [make_listing()]
    assert apply_filters(ls, None) is ls
