"""Зеркало GetGems (mirror.py): одна полная загрузка + изменения из потока вместо новых загрузок."""
import time
from decimal import Decimal

import pytest

import events
import mirror
import orchestrator as orch
import sources
import updates as up
import watch_lots
from config import tuning
from models import Marketplace
from tests.test_strike import sync
from tests.test_updates import COL, MRKT, NAME, NAMES, PORTALS, Redis, item

TON = 10**9


class Rd(Redis):
    """+ то, что зовёт orchestrator."""
    async def setex(self, k, ttl, v):
        self.d[k] = str(v)

    async def exists(self, *ks):
        return sum(bool(self.d.get(k)) for k in ks)


@pytest.fixture
def r(monkeypatch):
    monkeypatch.setattr(mirror, "names", {NAME})
    monkeypatch.setattr(mirror.settings, "UPDATES_LIVE", True)
    mirror.reset()
    r = Rd()
    r.d[up.CAUGHT] = str(int(time.time() * 1000))
    yield r
    mirror.reset()


def loaded(*items):
    return mirror.GetGemsClient(None, "").parse(list(items), NAME, COL)


async def full(r, *items, started=None):
    gen = await mirror.begin(r, NAME)
    assert await mirror.save(r, NAME, gen, loaded(*items), started or time.time())


async def prices(r):
    got = await mirror.read(r, NAME, COL)
    return got and {lot.nft_address: (lot.marketplace.value, lot.price_ton) for lot in got[0]}


@sync
async def test_load_plus_stream_equals_new_load(r):
    await full(r, item("a", 10 * TON), item("b", 10 * TON, MRKT), item("c", 10 * TON, PORTALS))
    for i in (item("a", 12 * TON), item("b"), item("n", 7 * TON, MRKT), item("n", 6 * TON, MRKT)):
        await up.to_mirror(r, i, NAMES, time.time())
    assert await prices(r) == {"a": ("GetGems", 12), "c": ("Portals", 10), "n": ("MRKT", 6)}
    lots, _ = await mirror.read(r, NAME, COL)
    assert {x.collection_address for x in lots} == {COL} and {x.collection_name for x in lots} == {NAME}


@sync
async def test_change_during_first_load_is_not_lost(r):
    t = time.time()
    await up.to_mirror(r, item("early", 5 * TON, MRKT), NAMES, t - 60)      # за минуту до загрузки: страница ещё из кэша
    await up.to_mirror(r, item("old", 5 * TON, MRKT), NAMES, t - 500)       # давно: загрузка уже знает лучше
    gen = await mirror.begin(r, NAME)
    await up.to_mirror(r, item("a"), NAMES, t + 1)                          # продан, пока качали
    await mirror.save(r, NAME, gen, loaded(item("a", 10 * TON), item("b", 10 * TON)), t)
    assert set(await prices(r)) == {"b", "early"}


@sync
async def test_new_full_load_replaces_old_changes(r):
    await full(r, item("a", 10 * TON))
    await up.to_mirror(r, item("a", 99 * TON), NAMES, time.time())
    later = time.time() + 1000
    r.d[up.CAUGHT] = str(int(later * 1000))
    await full(r, item("a", 11 * TON), started=later)
    assert await prices(r) == {"a": ("GetGems", 11)}


@sync
async def test_mirror_not_trusted(r, monkeypatch):
    assert await prices(r) is None                                           # его нет
    await full(r, item("a", 10 * TON))
    assert await prices(r)
    r.d[up.CAUGHT] = str(int((time.time() - tuning.MIRROR_LAG - 5) * 1000))   # поток отстал
    assert await prices(r) is None
    r.d[up.CAUGHT] = str(int(time.time() * 1000))
    monkeypatch.setattr(tuning, "MIRROR_FULL_EVERY", -1)                     # пора сверять
    assert await prices(r) is None
    monkeypatch.undo()


@sync
async def test_lost_changes_mean_full_load(r):
    await full(r, item("a", 10 * TON))
    del r.d[mirror.NEW.format(NAME)]                                         # Redis вытеснил изменения…
    assert await prices(r) is None
    await mirror.begin(r, NAME)                                              # …и запись началась заново
    r.d[mirror.NEW.format(NAME)][mirror.GEN] = "другой"
    assert await prices(r) is None


@sync
async def test_broken_stream_forgets_everything(r):
    await full(r, item("a", 10 * TON))
    gen = await mirror.begin(r, NAME)
    await up.forget(r)
    assert await prices(r) is None
    assert not await mirror.save(r, NAME, gen, loaded(item("a", 10 * TON)), time.time())   # загрузка шла в момент обрыва


@sync
async def test_unknown_collection_is_never_mirrored(r):
    assert await mirror.begin(r, "Незнакомая") is None


@sync
async def test_new_lot_wakes_watch_but_portals_does_not(r):
    await full(r)
    await up.to_mirror(r, item("p", 5 * TON, PORTALS), NAMES, time.time())
    await up.to_mirror(r, item("g"), NAMES, time.time())
    assert not r.d.get(events.WAKE_KEY)
    await up.to_mirror(r, item("m", 5 * TON, MRKT), NAMES, time.time())
    assert r.d[events.WAKE_KEY] == {NAME}


# ── загрузка коллекции ──
@pytest.fixture
def load(r, monkeypatch):
    calls = []

    async def fetch(self, ctx):
        calls.append(ctx.slug)
        ctx.complete = load_.complete
        return loaded(item("a", 10 * TON), item("b", 10 * TON, MRKT))

    async def search(self, q):
        return COL, NAME

    async def price(session):
        return Decimal("3")

    async def load_():
        return {x.nft_address: x.price_ton for x in await orch.NFTOrchestrator(r)._do_fetch_now(NAME)}
    load_.complete, load_.calls = True, calls
    monkeypatch.setattr(orch.GetGemsClient, "search_collection", search)
    monkeypatch.setattr(sources.GetGemsSource, "fetch", fetch)
    monkeypatch.setattr(orch, "_fetch_ton_price", price)
    monkeypatch.setattr(sources, "get_fragment_cookies", lambda: None)
    monkeypatch.setattr(sources.telegram_market, "enabled", False, raising=False)
    monkeypatch.setattr(sources.portals, "enabled", lambda: False)
    monkeypatch.setattr(orch.settings, "EVENTS_SHADOW", True)
    monkeypatch.setattr(orch.settings, "UPDATES_SHADOW", True)
    return load_


@sync
async def test_second_load_costs_no_requests(r, load):
    assert await load() == {"a": 10, "b": 10}
    await up.to_mirror(r, item("b", 8 * TON, MRKT), NAMES, time.time())
    assert await load() == {"a": 10, "b": 8}
    assert load.calls == [NAME]
    assert r.d[events.STATS_KEY]["loads"] == "1"                # сверки — только по настоящим загрузкам


@sync
async def test_partial_load_is_not_a_mirror(load):
    load.complete = False                                       # двойник не загрузился
    await load()
    await load()
    assert load.calls == [NAME, NAME]


@sync
async def test_switched_off_loads_as_before(r, load, monkeypatch):
    monkeypatch.setattr(orch.settings, "UPDATES_LIVE", False)
    await load()
    await load()
    assert load.calls == [NAME, NAME] and mirror.NEW.format(NAME) not in r.d


@sync
async def test_unreadable_mirror_falls_back_to_full_load(r, load):
    await load()
    r.d[mirror.LOTS.format(NAME)] = "мусор"
    assert await load() == {"a": 10, "b": 10} and load.calls == [NAME, NAME]


@sync
async def test_switching_off_drops_mirror(r, monkeypatch):
    """Выключили и снова включили: изменения за перерыв не записаны, старому зеркалу верить нельзя."""
    await full(r, item("a", 10 * TON))

    class Stop(BaseException):
        pass

    async def sleep(s):
        if s != 25:
            raise Stop
    monkeypatch.setattr(up.asyncio, "sleep", sleep)
    monkeypatch.setattr(up.settings, "UPDATES_LIVE", False)
    monkeypatch.setattr(up.settings, "UPDATES_SHADOW", False)
    with pytest.raises(Stop):
        await up.updates_loop(r)
    assert not r.d.get(mirror.LOTS.format(NAME)) and not r.d.get(mirror.NEW.format(NAME))


# ── слежка ──
async def overlay(r, monkeypatch, copy, pt_on=True):
    monkeypatch.setattr(watch_lots, "redis", r)
    by_addr = {x.nft_address: x for x in copy}
    told, fresh = await watch_lots._apply_stream(NAME, COL, by_addr, {Marketplace.PORTALS} if pt_on else set())
    return {a: (x.marketplace.value, x.price_ton) for a, x in by_addr.items()}, told, fresh


@sync
async def test_watch_sees_stream_on_top_of_copy(r, monkeypatch):
    a, b = item("a", 10 * TON), item("b", 10 * TON, MRKT)
    await full(r, a, b)
    for i in (item("a"), item("b", 9 * TON, MRKT), item("n", 7 * TON, MRKT), item("p", 5 * TON, PORTALS)):
        await up.to_mirror(r, i, NAMES, time.time())
    got, told, fresh = await overlay(r, monkeypatch, loaded(a, b))
    assert got == {"b": ("MRKT", 9), "n": ("MRKT", 7)}           # Portals — из своей ленты
    assert set(told) == {"a", "b", "n", "p"} and fresh
    r.d[up.CAUGHT] = str(int((time.time() - tuning.MIRROR_FRESH - 5) * 1000))
    assert not (await overlay(r, monkeypatch, loaded(a, b)))[2]    # поток отстал — нужна первая страница


@sync
async def test_watch_keeps_one_card_per_gift(r, monkeypatch, make_listing):
    await full(r)
    for addr, price in (("x", 9), ("y", 9), ("z", 9)):
        await up.to_mirror(r, item(addr, price * TON, MRKT), NAMES, time.time())

    def other(name, price, market):
        return make_listing(name=f"Myth Mask #{name}", nft_address=f"o{name}", price_ton=Decimal(price), marketplace=market)
    got, _, _ = await overlay(r, monkeypatch, [other("x", 8, Marketplace.PORTALS), other("y", 12, Marketplace.PORTALS),
                                               other("z", 12, Marketplace.FRAGMENT)])
    assert got == {"ox": ("Portals", 8), "y": ("MRKT", 9), "oz": ("Fragment", 12)}


@sync
async def test_no_mirror_no_overlay(r, monkeypatch):
    await mirror.begin(r, NAME)                                  # загрузка началась и не закончилась
    await up.to_mirror(r, item("n", 7 * TON, MRKT), NAMES, time.time())
    got, told, fresh = await overlay(r, monkeypatch, loaded(item("a", 10 * TON)))
    assert set(got) == {"a"} and not told and not fresh


@sync
async def test_old_event_does_not_beat_newer_stream(r, monkeypatch, make_listing):
    """Подарок купили на GetGems и выставили на MRKT: старое «продан» не должно убрать новый лот."""
    monkeypatch.setattr(watch_lots, "redis", r)
    now = time.time()
    r.d[events.GONE_KEY.format(NAME)] = {"b": f"burn|{int((now - 1000) * 1000)}", "c": f"burn|{int(now * 1000)}"}
    by_addr = {a: make_listing(nft_address=a, name=f"Myth Mask #{a}", marketplace=Marketplace.MRKT) for a in "bc"}
    await watch_lots._apply_events(NAME, COL, by_addr, {"b": now, "c": now})
    assert set(by_addr) == {"b"}


@pytest.fixture
def watch(r, monkeypatch):
    """_lots с копией из одного лота a=10; page — что отвечает первая страница."""
    st = {"asked": 0, "page": [item("a", 10 * TON)]}

    async def first_page(self, col):
        st["asked"] += 1
        return st["page"]

    async def copy(name):
        return loaded(item("a", 10 * TON))

    async def none(redis):
        return set()
    monkeypatch.setattr(watch_lots, "redis", r)
    monkeypatch.setattr(watch_lots.GetGemsClient, "first_page", first_page)
    monkeypatch.setattr(watch_lots.orchestrator, "read_copy", copy)
    monkeypatch.setattr(watch_lots, "hidden_set", none)
    monkeypatch.setattr(watch_lots.settings, "EVENTS_LIVE", False)
    monkeypatch.setattr(watch_lots.markets.portals, "enabled", lambda: False)
    for d in (watch_lots._fp_last, watch_lots._fp_lots, watch_lots._fp_at):
        monkeypatch.delitem(d, NAME, raising=False)

    async def look(**kw):
        return {x.nft_address: x.price_ton for x in await watch_lots._lots(NAME, **kw)}
    st["look"] = look
    return st


def ago(d, s):
    d[NAME] -= s


@sync
async def test_backup_page_catches_what_stream_missed(r, watch):
    await full(r, item("a", 10 * TON))
    watch["page"] = [item("a", 10 * TON), item("n", 7 * TON, MRKT)]
    assert await watch["look"]() == {"a": 10, "n": 7}
    assert [k.split("|")[1] for k in r.d[mirror.PAGE_FIRST]] == ["n"]


@sync
async def test_backup_page_is_rare(r, watch):
    await full(r, item("a", 10 * TON))
    await watch["look"]()
    ago(watch_lots._fp_last, tuning.FP_BACKUP / 2)
    await watch["look"]()
    assert watch["asked"] == 1
    ago(watch_lots._fp_last, tuning.FP_BACKUP)
    await watch["look"](fresh_page=False)                        # разбудила лента — без запроса
    assert watch["asked"] == 1
    await watch["look"]()
    assert watch["asked"] == 2


@sync
async def test_cached_page_does_not_undo_stream(r, watch):
    """Страница GetGems из кэша ещё показывает старую цену и проданный лот."""
    await full(r, item("a", 10 * TON))
    await up.to_mirror(r, item("a", 12 * TON), NAMES, time.time())
    await up.to_mirror(r, item("s"), NAMES, time.time())
    watch["page"] = [item("a", 10 * TON), item("s", 5 * TON)]
    assert await watch["look"]() == {"a": 12}
    assert not r.d.get(mirror.PAGE_FIRST)


@sync
async def test_late_stream_returns_to_old_way(r, watch):
    await full(r, item("a", 10 * TON))
    r.d[up.CAUGHT] = str(int((time.time() - tuning.MIRROR_FRESH - 5) * 1000))
    for n in (1, 2):
        await watch["look"]()
        assert watch["asked"] == n
        ago(watch_lots._fp_last, watch_lots.FAST_EVERY)          # раз в FAST_EVERY, а не в FP_BACKUP
