import asyncio
import json
from decimal import Decimal

from live import tme_slug, is_hidden
from orchestrator import NFTOrchestrator
import sources


def test_tme_slug():
    assert tme_slug("Hoarse Horse #9321") == "HoarseHorse-9321"
    assert tme_slug("Durov's Cap #5") == "DurovsCap-5"
    # 07.12.2026: имена с GetGems — кривой апостроф и дефисы; раньше t.me уводил
    # на telegram.org, и лот считался сгоревшим
    assert tme_slug("Durov’s Cap #5") == "DurovsCap-5"
    assert tme_slug("B-Day Candle #12") == "BDayCandle-12"
    assert tme_slug("Jack-in-the-Box #7") == "JackintheBox-7"


def test_is_hidden(make_listing):
    lot = make_listing(nft_address="A", price_ton=Decimal("7"))
    assert is_hidden(lot, {"b:A"})                       # сгорел — всегда
    assert is_hidden(lot, {"s:A:7"})                     # продан по этой цене
    assert not is_hidden(lot, {"s:A:8"})                 # снова выставлен по другой цене
    assert not is_hidden(lot, set())


def test_memory_cache_reparses_only_on_new_version(make_listing, fake_redis):
    """В1: список разбирается из Redis один раз на версию данных."""
    o = NFTOrchestrator(fake_redis)
    slug = "Myth Masks"
    payload = json.dumps([vars(make_listing(nft_address=str(i))) for i in range(3)], default=str)
    fake_redis.data.update({o._cache_key(slug): payload, o.ver_key(slug): "v1"})

    first = asyncio.run(o.fetch_listings(slug))
    second = asyncio.run(o.fetch_listings(slug))
    assert len(first) == 3 and second is first          # второй раз — из памяти

    fake_redis.data[o._cache_key(slug)] = json.dumps([vars(make_listing(nft_address="x"))], default=str)
    fake_redis.data[o.ver_key(slug)] = "v2"            # пришли свежие данные
    third = asyncio.run(o.fetch_listings(slug))
    assert [lot.nft_address for lot in third] == ["x"]


def test_tme_stub_page_is_not_alive(monkeypatch):
    """200 без таблицы подарка — заглушка t.me (тормозит), а не «жив»; 302 на telegram.org — сгорел."""
    import asyncio
    import live

    class Resp:
        def __init__(self, status, body=b"", location=""):
            self.status, self.headers = status, {"Location": location}
            self.content = type("C", (), {"read": staticmethod(lambda n=-1: _aret(body))})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    async def _aret(v):
        return v

    class Session:
        def __init__(self, resp):
            self.resp = resp

        def get(self, *a, **k):
            return self.resp

    async def run(resp):
        live._tme_pause_until = 0.0
        live._tme_last = 0.0
        return await live._tme_burned(Session(resp), "Myth Mask #1")

    real = b"<table><tr><th>Model</th><td>Zorro <mark>1%</mark></td></tr></table>"
    stub = b"<html><title>Telegram: Collectible Gift</title></html>"
    assert asyncio.run(run(Resp(200, real))) is False
    assert asyncio.run(run(Resp(200, stub))) is None
    assert live._tme_pause_until > 0                      # заглушка — пауза для t.me
    assert asyncio.run(run(Resp(302, location="https://telegram.org/"))) is True


class _LiveRedis:
    """Хватает для live_status: история, hidden, флаги «жив»."""
    def __init__(self):
        self.kv, self.z = {}, {}

    async def get(self, k):
        return self.kv.get(k)

    async def setex(self, k, ttl, v):
        self.kv[k] = v

    async def mget(self, keys):
        return [self.kv.get(k) for k in keys]

    async def zrangebyscore(self, key, lo, hi):
        return [m for m, s in self.z.items() if s >= lo]

    async def zadd(self, key, mapping):
        self.z.update(mapping)

    async def zremrangebyscore(self, key, lo, hi):
        self.z = {m: s for m, s in self.z.items() if not (lo <= s <= hi)}


def test_live_crafted_never_asks_tme(monkeypatch, make_listing):
    """Крафтовые не сгорают: t.me не спрашиваем; пропал из выдачи — сразу SOLD."""
    import asyncio
    import live
    asked = []

    async def fake_tme(session, name):
        asked.append(name)
        return False

    async def no_history(redis, col_addr):
        return {}
    monkeypatch.setattr(live, "_tme_burned", fake_tme)
    monkeypatch.setattr(live, "_history", no_history)
    on_screen = make_listing(uid="p:1", nft_address="a1", name="Myth Mask #1", model="Fatality")
    items = [
        {"address": "a1", "name": "Myth Mask #1", "price_ton": "5", "model": "Fatality"},    # крафт, на месте
        {"address": "a2", "name": "Myth Mask #2", "price_ton": "5", "model": "Fatality"},    # крафт, пропал
        {"address": "a3", "name": "Myth Mask #3", "price_ton": "5", "model": "Kitsune"},     # обычный, пропал
    ]
    res = asyncio.run(live.live_status(_LiveRedis(), [on_screen], items, crafted={"Fatality"}))
    assert res == {"a2": live.SOLD, "a3": live.SOLD}      # обычный: t.me сказал «жив» → продан
    assert asked == ["Myth Mask #3"]                       # про крафтовые t.me не спрашивали


def test_live_check_now_ignores_alive_cache(monkeypatch, make_listing):
    """Глазик: t.me спрашиваем сразу, даже если «жив» помнится, и сверх лимита запросов."""
    import asyncio
    import live
    asked = []

    async def fake_tme(session, name):
        asked.append(name)
        return True

    async def no_history(redis, col_addr):
        return {}
    monkeypatch.setattr(live, "_tme_burned", fake_tme)
    monkeypatch.setattr(live, "_history", no_history)
    monkeypatch.setattr(live, "TME_PER_CALL", 0)            # обычный лимит исчерпан
    r = _LiveRedis()
    r.kv["nft:tme:alive:a1"] = "1"                           # «жив» помнится
    lots = [make_listing(uid="p:1", nft_address="a1", name="Myth Mask #1", model="Zorro"),
            make_listing(uid="p:2", nft_address="a2", name="Myth Mask #2", model="Zorro")]
    items = [{"address": "a1", "name": "Myth Mask #1", "price_ton": "5", "model": "Zorro"},
             {"address": "a2", "name": "Myth Mask #2", "price_ton": "5", "model": "Zorro"}]
    res = asyncio.run(live.live_status(r, lots, items, check_now={"a1"}))
    assert res == {"a1": live.BURNED} and asked == ["Myth Mask #1"]


def test_fresh_cache_saved_under_collection_key(monkeypatch, make_listing, fake_redis):
    """Свежая выдача ложится под nft:listings:<коллекция>, а не под именем подарка.
    28.11–04.12.2026 ключ затирался в цикле склейки карточек — свежий кэш не находился,
    и коллекция перекачивалась целиком на каждый опрос (429 от GetGems)."""
    import orchestrator as orch
    from decimal import Decimal

    async def search(self, q):
        return ("EQcol", "Myth Masks")

    async def gg_lots(self, ctx):
        return [make_listing(uid="g:a1", nft_address="a1", name="Myth Mask #1"),
                make_listing(uid="g:a2", nft_address="a2", name="Myth Mask #2")]

    async def price(session):
        return Decimal("3")
    monkeypatch.setattr(orch.GetGemsClient, "search_collection", search)
    monkeypatch.setattr(sources.GetGemsSource, "fetch", gg_lots)
    monkeypatch.setattr(orch, "_fetch_ton_price", price)
    monkeypatch.setattr(sources, "get_fragment_cookies", lambda: None)
    monkeypatch.setattr(sources.telegram_market, "enabled", False, raising=False)

    asyncio.run(NFTOrchestrator(fake_redis)._do_fetch("Myth Masks"))
    assert "nft:listings:Myth Masks" in fake_redis.data
    assert not any("#" in k for k in fake_redis.data)


def test_live_uses_server_names_not_client(monkeypatch, make_listing, fake_redis):
    """К1 аудита 09.12.2026: имя подарка для t.me — только с сервера.
    Раньше чужое имя к настоящему адресу (t.me: «нет такого» → редирект) прятало лот
    у всех навсегда. Теперь клиент присылает лишь адреса; незнакомые сервер пропускает."""
    import asyncio
    import live

    async def run():
        lots = [make_listing(uid="p:1", nft_address="a1", name="Myth Mask #1", price_ton=Decimal("5")),
                make_listing(uid="p:2", nft_address="a2", name="Myth Mask #2", price_ton=Decimal("7"))]
        await live.remember_shown(fake_redis, lots)          # /listings показал оба
        now = lots[:1]                                         # a2 потом пропал из выдачи
        return await live.trusted_items(fake_redis, now, ["a1", "a2", "evil", "a1"])

    items = asyncio.run(run())
    assert items == [
        {"address": "a1", "name": "Myth Mask #1", "price_ton": "5", "model": None, "backdrop": None},   # из выдачи
        {"address": "a2", "name": "Myth Mask #2", "price_ton": "7", "model": None, "backdrop": None},   # из памяти показа
    ]                                                          # «evil» и повтор a1 отброшены


def test_live_forged_name_cannot_burn(monkeypatch, make_listing):
    """Клиент прислал настоящий адрес с выдуманным именем: t.me спрашиваем по имени сервера,
    и раз подарок жив — ничего не прячем."""
    import asyncio
    import live
    asked = []

    async def fake_tme(session, name):
        asked.append(name)
        return name != "Myth Mask #1"        # «сгорел» только для чужого имени

    async def no_history(redis, col_addr):
        return {}
    monkeypatch.setattr(live, "_tme_burned", fake_tme)
    monkeypatch.setattr(live, "_history", no_history)
    r = _LiveRedis()
    lots = [make_listing(uid="p:1", nft_address="a1", name="Myth Mask #1", model="Zorro")]

    async def run():
        items = await live.trusted_items(r, lots, ["a1"])
        return await live.live_status(r, lots, items, check_now={"a1"})

    assert asyncio.run(run()) == {}
    assert asked == ["Myth Mask #1"] and not r.z


def test_background_fetch_does_not_evict_hot_collections(make_listing, fake_redis):
    """Шаг 6 аудита: подогрев 15+ коллекций не вытесняет из памяти те, что смотрят люди.
    В память кладёт только запрос пользователя; свежая загрузка обновляет уже лежащее там."""
    o = NFTOrchestrator(fake_redis)
    hot = "Myth Masks"
    fake_redis.data.update({o._cache_key(hot): json.dumps([vars(make_listing())], default=str),
                            o.ver_key(hot): "v1"})
    asyncio.run(o.fetch_listings(hot))                                   # человек открыл
    for i in range(20):                                                   # подогрев по кругу
        asyncio.run(o._store(f"Warm {i}", [make_listing(nft_address=f"w{i}")]))
    assert list(o._mem) == [hot]
    asyncio.run(o._store(hot, [make_listing(nft_address="new")]))         # свежие данные
    assert [lot.nft_address for lot in asyncio.run(o.fetch_listings(hot))] == ["new"]


def test_current_price_priority(make_listing):
    """Шаг 13 аудита: какая цена свежее — первая страница, память или полная выдача."""
    import live
    lot = make_listing(price_ton=Decimal("9"), fetched_at=100.0)
    assert live._current_price("7", "8|50", lot) == "7"            # первая страница — главнее всех
    assert live._current_price(None, "8|50", lot) == "9"           # выдача новее памяти
    assert live._current_price(None, "8|150", lot) == "8"          # память новее выдачи
    assert live._current_price(None, "8|150", None) == "8"
    assert live._current_price(None, None, lot) == "9"
    assert live._current_price(None, None, None) is None
    assert live._differs("7", "7.0") is False and live._differs("7", "8") is True
    assert live._differs(None, "8") is False and live._differs("7", "") is False


def test_lot_index_built_once_per_listing_version(make_listing):
    """perf-аудит 10.12: индекс адрес → лот строится один раз на версию выдачи."""
    import live
    lots = [make_listing(uid=f"g:{i}", nft_address=f"a{i}") for i in range(3)]
    first = live.lot_index(lots)
    assert live.lot_index(lots) is first and first["a1"] is lots[1]
    assert live.lot_index(list(lots)) is not first          # новая версия данных — новый индекс
    for i in range(live._INDEX_MAX + 3):                    # старые вытесняются, размер ограничен
        live.lot_index([make_listing(uid=f"x:{i}", nft_address=f"x{i}")])
    assert len(live._indexes) <= live._INDEX_MAX


def test_background_full_loads_queue_two_at_a_time(fake_redis, monkeypatch):
    """Шаг 5 (13.12.2026): фоновых полных загрузок разом не больше BG_LOADS, людские — без очереди."""
    import net
    import orchestrator as orch_mod
    o = orch_mod.NFTOrchestrator(fake_redis)
    running, peak = set(), {"bg": 0, "all": 0}

    async def slow(slug):
        running.add(slug)
        peak["all"] = max(peak["all"], len(running))
        if net.gg_background.get():
            peak["bg"] = max(peak["bg"], sum(1 for s in running if s.startswith("bg")))
        await asyncio.sleep(0.05)
        running.discard(slug)
        return []
    monkeypatch.setattr(o, "_do_fetch_now", slow)

    async def bg(slug):
        net.gg_background.set(True)
        return await o._do_fetch(slug)

    for i in range(6):                                 # у фоновых копия уже есть — это обновления
        fake_redis.data[o._stale_key(f"bg{i}")] = "[]"

    async def main():
        await asyncio.gather(*(asyncio.create_task(bg(f"bg{i}")) for i in range(6)),
                             *(o._do_fetch(f"user{i}") for i in range(3)))
    asyncio.run(main())
    assert peak["bg"] == orch_mod.BG_LOADS            # фон — строго по очереди
    assert peak["all"] >= orch_mod.BG_LOADS + 3       # люди не ждали фон



def test_cold_background_load_skips_the_queue(fake_redis, monkeypatch):
    """Копии нет совсем (новая слежка) — первая загрузка без очереди, даже фоновая."""
    import net
    import orchestrator as orch_mod
    o = orch_mod.NFTOrchestrator(fake_redis)
    done = []

    async def now(slug):
        done.append(slug)
        return []
    monkeypatch.setattr(o, "_do_fetch_now", now)

    async def main():
        net.gg_background.set(True)
        for _ in range(orch_mod.BG_LOADS):
            await o._bg_loads.acquire()                # очередь занята обновлениями
        await asyncio.wait_for(o._do_fetch("Lol Pops"), 1)
    asyncio.run(main())
    assert done == ["Lol Pops"]


def test_portfolio_loads_one_by_one_and_gives_way(fake_redis, monkeypatch):
    """27.12.2026: Portfolio с десятками коллекций забивал лимит GetGems, и поиск у всех стоял по 10 минут.
    Загрузка наперёд — по одной и с правами фона; коллекцию начал ждать человек — дальше как для человека."""
    import net
    import orchestrator as orch_mod
    o = orch_mod.NFTOrchestrator(fake_redis)
    fake_redis.data[o._stale_key("Есть")] = "[]"
    running, log, gate = [], [], asyncio.Event()

    async def slow(slug):
        running.append(slug)
        log.append((slug, len(running), net._klass()))
        if slug == "A":
            await gate.wait()
            log.append(("A потом", len(running), net._klass()))
        await asyncio.sleep(0)
        running.remove(slug)
        return [slug]
    monkeypatch.setattr(o, "_do_fetch_now", slow)

    async def main():
        for name in ("A", "Есть", "B", "A", "C"):
            o.prefetch(name)
        await asyncio.sleep(0.01)
        assert log == [("A", 1, "b")]                                  # остальные ждут очереди
        assert await o.fetch_listings("C") == ["C"]                    # человек открыл C — не ждёт A
        assert log[1] == ("C", 2, "u")
        human = asyncio.create_task(o.fetch_listings("A"))             # …и A, которая уже грузится фоном
        await asyncio.sleep(0.01)
        gate.set()
        assert await human == ["A"] and ("A потом", 1, "u") in log
        fake_redis.data[o._stale_key("C")] = "[]"
        await asyncio.gather(*o._ahead_job.values())
        assert net.gg_urgent.get() is None                             # метка не утекла к вызвавшему
    asyncio.run(main())
    assert log[-1] == ("B", 1, "b") and [x[0] for x in log].count("C") == 1 and not o._ahead


def test_copy_is_stored_once_and_compressed(make_listing, fake_redis):
    """13.12.2026 (п.8): копия — один раз, сжатой, в запасном ключе; свежий ключ — метка.
    Читается обратно та же выдача; копии старого вида (JSON как есть) тоже читаются."""
    import lotcodec
    lots = [make_listing(uid=f"g:{i}", nft_address=str(i), name=f"Myth Mask #{i}", price_ton=Decimal(str(10 + i)),
                         listing_url=f"https://getgems.io/nft/{i}") for i in range(300)]
    o = NFTOrchestrator(fake_redis)
    asyncio.run(o._store("Myth Masks", lots))
    assert fake_redis.data["nft:listings:Myth Masks"] == "1"
    packed = fake_redis.data["nft:listings:stale:Myth Masks"]
    plain = json.dumps([vars(x) for x in lots], default=str)
    assert packed.startswith(lotcodec.COPY_MARK) and len(packed) * 3 < len(plain)
    o2 = NFTOrchestrator(fake_redis)                     # другой процесс: памяти нет — читает из Redis
    got, fresh = asyncio.run(o2._from_cache("Myth Masks"))
    assert fresh and [(x.nft_address, x.price_ton, x.listing_url) for x in got] == [(x.nft_address, x.price_ton, x.listing_url) for x in lots]
    # копия старого вида: JSON прямо в ключе
    fake_redis.data["nft:listings:stale:Old"] = plain
    fake_redis.data["nft:listings:ver:Old"] = "v1"
    got, fresh = asyncio.run(NFTOrchestrator(fake_redis)._from_cache("Old"))
    assert not fresh and len(got) == 300
