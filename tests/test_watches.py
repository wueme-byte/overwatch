"""Слежки «Следить»: хранилище (watches.py), что подходит и что новое (watcher.py), API."""
import asyncio
import time
from decimal import Decimal

import pytest
from fastapi import HTTPException

import catalog
import alert_send
import floor_drop
import alert_compose
import watcher
import watches
from alerts_text import lang_of, t
from watch_match import LotIndex, context, matching
from models import Marketplace
from routes import watches as route


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "watches.db")
    monkeypatch.setattr(watches, "DB_PATH", path)
    return path


@pytest.fixture(autouse=True)
def copies_exist(monkeypatch):
    """В тестах прохода у коллекций копия есть (без неё проход её пропускает, 13.12.2026)."""
    async def yes(name):
        return True
    monkeypatch.setattr(watcher.orchestrator, "has_copy", yes)


def W(**kw):
    d = dict(id=1, user_id=7, collection="Myth Masks", models=[], backdrops=[],
             markets=list(watches.MARKETS), mode="any", price=None)
    d.update(kw)
    return d


def lot(make_listing, addr, price, model="Pink Crush", bg="Black", market=Marketplace.PORTALS, cur="TON"):
    return make_listing(uid=f"x:{addr}", nft_address=addr, name=f"Myth Mask #{addr}", price_ton=Decimal(price),
                        model=model, attributes={"Backdrop": bg}, marketplace=market, currency=cur)


# ── хранилище ───────────────────────────────────────────────────────────

def test_add_list_toggle_delete(db):
    w = watches.add(7, "Myth Masks", ["Pink Crush"], ["Black"], ["Portals"], "price", 11.0)
    assert w["models"] == ["Pink Crush"] and w["active"] and w["price"] == 11.0
    assert [x["id"] for x in watches.of_user(7)] == [w["id"]]
    assert watches.of_user(8) == []
    assert not watches.set_active(w["id"], 8, False)          # чужую не выключить
    assert watches.set_active(w["id"], 7, False)
    assert watches.running() == []
    assert watches.set_active(w["id"], 7, True)
    assert len(watches.running()) == 1
    assert not watches.delete(w["id"], 8)
    assert watches.delete(w["id"], 7) and watches.of_user(7) == []


def test_owner_has_more_places(db, monkeypatch):
    """19.12.2026: владельцу (ADMIN_CHAT_ID) — OWNER_MAX мест, остальным — MAX_PER_USER."""
    monkeypatch.setattr(watches, "OWNER_ID", 42)
    assert watches.limit_for(42) == watches.OWNER_MAX == 10
    assert watches.limit_for(7) == watches.MAX_PER_USER == 5
    for i in range(watches.OWNER_MAX):
        watches.add(42, "Myth Masks", [], [], ["GetGems"], "price", float(i + 1))
    with pytest.raises(watches.LimitReached):
        watches.add(42, "Myth Masks", [], [], ["GetGems"], "any", None)
    assert watches.overview()["full"] == 1


def test_limit_per_user(db):
    for i in range(watches.MAX_PER_USER):
        watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", float(i + 1))
    with pytest.raises(watches.LimitReached):
        watches.add(7, "Myth Masks", [], [], ["GetGems"], "any", None)
    watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 1.0)   # повтор нажатия — не новая, не лимит
    watches.add(8, "Myth Masks", [], [], ["GetGems"], "any", None)   # у другого — свой счёт


def test_pause_and_block(db):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "any", None)
    watches.pause(w["id"], 7, until=2_000)
    assert watches.running(now=1_000) == []
    assert len(watches.running(now=3_000)) == 1
    watches.block_user(7)
    assert watches.running(now=3_000) == []
    watches.add(7, "Plush Pepes", [], [], ["GetGems"], "any", None)   # новая слежка — пробуем снова
    assert len(watches.running(now=3_000)) == 2


# ── что подходит ────────────────────────────────────────────────────────

def test_matching_filters_and_price(make_listing):
    lots = [lot(make_listing, "a", "11.6"), lot(make_listing, "b", "11.8"),
            lot(make_listing, "c", "10", model="Night Owl"), lot(make_listing, "d", "9", bg="Onyx"),
            lot(make_listing, "e", "9.5", market=Marketplace.MRKT), lot(make_listing, "f", "5", cur="USDT")]
    w = W(models=["Pink Crush"], backdrops=["Black"], markets=["Portals"])
    idx = LotIndex(lots)

    def ids(w):
        return [x.nft_address for x in matching(w, idx)[0]]

    assert ids(w) == ["a", "b"]
    assert ids({**w, "mode": "cheaper", "price": 11.8}) == ["a"]
    assert ids({**w, "mode": "price", "price": 11.8}) == ["a", "b"]
    assert matching({**w, "mode": "price", "price": 5.0}, idx)[1] == Decimal("11.6")   # самое дешёвое без условия


def test_model_floor_tool(make_listing):
    lots = [lot(make_listing, "a", "9.0"), lot(make_listing, "b", "10.0"), lot(make_listing, "c", "10.5"),
            lot(make_listing, "d", "20", model="Night Owl"), lot(make_listing, "e", "30", model="Night Owl")]
    idx = LotIndex(lots)
    w = W(tool="model", mode="tool", params={"under": 8, "min_lots": 3})
    assert [x.nft_address for x in matching(w, idx)[0]] == ["a"]        # 9.0 ≤ 10.0 × 0.92; у Night Owl лотов < 3
    ctx = context(w, lots[0], idx)
    assert ctx["on_sale"] == 3 and ctx["vs_model"][1] == Decimal("10.0")
    assert matching({**w, "params": {"under": 12, "min_lots": 3}}, idx)[0] == []   # 9.0 > 10 × 0.88 = 8.8


def test_black_hunter_tool(make_listing):
    """13.12: чёрный лот дешевле других лотов СВОЕГО фона (чёрный фон стоит в разы дороже флора;
    Black и Onyx Black — по-разному)."""
    lots = [lot(make_listing, "a", "10", bg="Amber"), lot(make_listing, "b", "10.2", bg="Amber"),
            lot(make_listing, "c", "10.5", bg="Amber"), lot(make_listing, "x", "25", bg="Black"),
            lot(make_listing, "y", "31", bg="Black"), lot(make_listing, "z", "32", bg="Black"),
            lot(make_listing, "q", "40", bg="Black"), lot(make_listing, "o1", "20", bg="Onyx Black"), lot(make_listing, "o2", "22", bg="Onyx Black"),
            lot(make_listing, "o3", "23", bg="Onyx Black")]
    idx = LotIndex(lots)
    assert idx.floor == Decimal("10")                                     # 13.12: флор — самый дешёвый лот, как в Search
    w = W(tool="black", mode="tool", backdrops=["Black", "Onyx Black"], params={"under": 15})
    # Black 25 ≤ 31×0.85; Onyx 20 — дешевле всех Black, но среди Onyx Black обычная цена (22×0.85 = 18.7)
    assert [x.nft_address for x in matching(w, idx)[0]] == ["x"]
    assert matching({**w, "params": {"under": 25}}, idx)[0] == []          # 25 > 31×0.75
    assert matching({**w, "backdrops": ["Onyx Black"]}, idx)[0] == []
    thin = LotIndex([lot(make_listing, "p", "5", bg="Black"), lot(make_listing, "s", "30", bg="Black")])
    assert matching(w, thin)[0] == []                                     # других Black один — не с чем сравнить
    ctx = context(w, idx.by_backdrop["Black"][0], idx)
    assert ctx["vs_backdrop"][1] == Decimal("31")


def test_alert_text_languages(make_listing):
    assert lang_of("ru") == "ru" and lang_of("pt-br") == "en" and lang_of(None) == "en"
    assert t("ru", "new_many", n=3) == "Новых лотов: 3"
    assert t("xx", "new_many", n=2) == "2 new lots"
    a = lot(make_listing, "a", "9.0")
    idx = LotIndex([a, lot(make_listing, "b", "10"), lot(make_listing, "c", "11")])
    cap = watcher._caption({**W(mode="price", price=12.0), "lang": "ru"}, [a], idx=idx, checked=True)
    # 14.12: у цены в подписи — «💎 GRAM», у количества — «шт.»
    assert "Ваша цена 12 💎 GRAM" in cap and "от флора модели 10 💎 GRAM" in cap and "таких в продаже: 3 шт." in cap
    # 15.12 владелец: без «цена проверена только что» и «нашли через N с»
    assert "цена проверена" not in cap and "нашли через" not in cap
    en = watcher._caption({**W(mode="price", price=12.0), "lang": "en"}, [a], idx=idx, checked=True)
    assert "vs model floor 10 💎 GRAM" in en and "3 of this model on sale" in en


def test_candidates_rules(make_listing):
    a = lot(make_listing, "a", "11.6")
    pw = W(mode="price", price=12.0)
    # первая проверка молчит всегда: что продаётся сейчас, видно в Search (13.12.2026)
    assert watcher.candidates(W(mode="any"), [a], {}, True, 0) == []
    assert watcher.candidates(pw, [a], {}, True, 0) == []
    sent = {"a": {"seen_price": 11.6, "sent_price": 11.6, "sent_at": 1000}}
    assert watcher.candidates(pw, [a], sent, True, 0) == []
    # новый лот — да; тот же по той же цене — нет
    assert watcher.candidates(pw, [a], {}, False, 2000) == [a]
    assert watcher.candidates(pw, [a], sent, False, 5000) == []
    # подешевел на 1 % — нет; на 3 %, но через 5 мин — нет; через 11 мин — да
    a1 = lot(make_listing, "a", "11.48")
    a3 = lot(make_listing, "a", "11.25")
    assert watcher.candidates(pw, [a1], sent, False, 5000) == []
    assert watcher.candidates(pw, [a3], sent, False, 1000 + 300) == []
    assert watcher.candidates(pw, [a3], sent, False, 1000 + 660) == [a3]
    # 0.05 TON — это 3 % у дешёвого лота, но меньше 0.1 TON — нет
    cheap = {"c": {"seen_price": 1.5, "sent_price": 1.5, "sent_at": 0}}
    assert watcher.candidates(pw, [lot(make_listing, "c", "1.45")], cheap, False, 9999) == []
    # видели, но не писали (проверка не прошла): та же цена — нет, другая — да
    seen = {"a": {"seen_price": 11.6, "sent_price": None, "sent_at": None}}
    assert watcher.candidates(pw, [a], seen, False, 9999) == []
    assert watcher.candidates(pw, [a3], seen, False, 9999) == [a3]
    # «любой новый»: подешевевший старый лот — не новость
    assert watcher.candidates(W(mode="any"), [a3], sent, False, 9999) == []


def test_lot_memory_and_message_log(db):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0)
    watches.remember(w["id"], {"a": 11.6}, {"b": 11.0}, now=1000, first=True)
    mem = watches.lots_of(w["id"])
    assert mem["a"]["sent_price"] is None and mem["b"]["sent_price"] == 11.0
    assert watches.get(w["id"])["checked_at"] == 1000
    watches.log_message(7, w["id"], now=1000)
    watches.log_message(7, 999, now=1000)
    assert watches.messages_last_hour(7, w["id"], now=1500) == (1, 2)
    assert watches.messages_last_hour(7, w["id"], now=1000 + 3601) == (0, 0)
    watches.prune(now=1000 + 8 * 86400)
    assert watches.lots_of(w["id"]) == {}
    watches.block_user(7)
    watches.unblock_user(7)
    assert len(watches.running()) == 1


@pytest.fixture
def fake_watch_env(db, make_listing, monkeypatch):
    state = {"lots": [], "sent": [], "ok": True, "prices": {}}

    async def fake_lots(name, fresh_page=True):
        return state["lots"]

    async def fake_tg(w, col):
        return []

    async def fake_send(w, batch, idx=None, checked=False, also=None, worth=None):
        state["sent"].append([x.nft_address for x in batch])
        state.setdefault("also", []).append(also or [])
        return state["ok"]

    async def fake_price(session, addr):
        return state["prices"].get(addr, "11.6")

    import firstpage
    monkeypatch.setattr(watcher, "_lots", fake_lots)
    monkeypatch.setattr(watcher, "_telegram", fake_tg)
    monkeypatch.setattr(watcher, "_send", fake_send)
    monkeypatch.setattr(watcher, "intervals", lambda groups, act=None: {n: 0 for n in groups})   # каждый вызов — проверка
    monkeypatch.setattr(watcher, "_verified_at", [])
    monkeypatch.setattr(firstpage, "_sale_price", fake_price)
    return state


@pytest.mark.parametrize("average, sent", [("9", [["d"]]), ("11", [["d"], ["d"]])])
def test_clearly_bad_by_sales_is_not_sent(fake_watch_env, make_listing, monkeypatch, average, sent):
    """26.12: лот 11.6 при средней цене продаж 9 (+29 %) Under model не шлёт, при 11 (+5 %) — шлёт. Search пишет всегда."""
    import usual
    st = fake_watch_env

    async def known(collection, lots):
        return {x.nft_address: usual.Usual(Decimal(average), 3) for x in lots}
    monkeypatch.setattr(usual, "assess", known)
    base = [lot(make_listing, a, p, model="M") for a, p in (("a", "15"), ("b", "15.5"), ("c", "16"))]
    watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "tool", None, tool="model", params={"under": "8%"})
    watches.add(8, "Myth Masks", [], [], list(watches.MARKETS), "price", 12.0)
    st["lots"] = base
    assert asyncio.run(watcher.check_once()) == 0
    st["lots"] = [*base, lot(make_listing, "d", "11.6", model="M")]
    assert asyncio.run(watcher.check_once()) == len(sent) and st["sent"] == sent


def test_check_once_verifies_and_dedupes(fake_watch_env, make_listing):
    st = fake_watch_env
    w = watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "price", 12.0)
    st["lots"] = [lot(make_listing, "a", "11.6")]
    assert asyncio.run(watcher.check_once()) == 0 and st["sent"] == []                    # уже продавался — молчим
    assert asyncio.run(watcher.check_once()) == 0                                        # повтор — тоже
    st["lots"] = [lot(make_listing, "a", "11.6"), lot(make_listing, "b", "11.0")]
    st["prices"]["b"] = None                                                             # b уже продан
    assert asyncio.run(watcher.check_once()) == 0
    st["lots"].append(lot(make_listing, "c", "11.0"))
    st["prices"]["c"] = "12.9"                                                           # c подорожал выше 12
    assert asyncio.run(watcher.check_once()) == 0
    st["lots"].append(lot(make_listing, "d", "11.0"))
    st["prices"]["d"] = "11.0"
    assert asyncio.run(watcher.check_once()) == 1 and st["sent"][-1] == ["d"]
    assert watches.get(w["id"])["hits"] == 1


def test_check_once_cap_and_summary(fake_watch_env, make_listing, monkeypatch):
    st = fake_watch_env
    monkeypatch.setattr(watcher, "MAX_PER_WATCH_HOUR", 2)
    watches.add(7, "Myth Masks", [], [], ["Telegram"], "any", None)
    st["lots"] = [lot(make_listing, "z", "9", market=Marketplace.TELEGRAM)]
    asyncio.run(watcher.check_once())                                                    # any: только запомнил
    assert st["sent"] == []
    st["lots"] += [lot(make_listing, x, "9", market=Marketplace.TELEGRAM) for x in "pq"]
    asyncio.run(watcher.check_once())
    assert st["sent"][-1] == ["p"] or len(st["sent"]) == 2                              # 2 одиночных
    st["lots"] += [lot(make_listing, x, "9", market=Marketplace.TELEGRAM) for x in "rs"]
    assert asyncio.run(watcher.check_once()) == 0                                        # потолок 2/час
    assert set(watches.lots_of(1)) == {"z", "p", "q"}                                    # r, s ждут


def test_blocked_user_paused(fake_watch_env, make_listing):
    st = fake_watch_env
    watches.add(7, "Myth Masks", [], [], ["Telegram"], "price", 12.0)
    st["lots"], st["ok"] = [lot(make_listing, "g", "10", market=Marketplace.TELEGRAM)], False
    asyncio.run(watcher.check_once())                     # первая проверка — только запомнила
    st["lots"].append(lot(make_listing, "h", "10", market=Marketplace.TELEGRAM))
    asyncio.run(watcher.check_once())                     # новый лот — написать не вышло
    assert watches.running() == []


def test_migrate_memory_from_redis(db, monkeypatch):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0)

    class R:
        async def smembers(self, key):
            return {"·", "a|11.6", "b|12"} if key == f"watch:known:{w['id']}" else set()
    monkeypatch.setattr(watcher, "redis", R())
    assert asyncio.run(watcher.migrate_from_redis()) == 1
    mem = watches.lots_of(w["id"])
    assert mem["a"]["sent_price"] == 11.6 and mem["b"]["sent_price"] == 12.0
    assert watches.get(w["id"])["checked_at"] is not None


# ── API ─────────────────────────────────────────────────────────────────

@pytest.fixture
def api(db, monkeypatch):
    async def cols():
        return [{"name": "Myth Masks", "address": "EQmyth", "image": None}]
    async def cheapest(*a):
        return Decimal("11.80")
    monkeypatch.setattr(catalog, "collections_list", cols)
    monkeypatch.setattr(route.watch_lots, "cheapest_now", cheapest)
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 0)


def test_api_needs_telegram_signature(api):
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.list_watches(route.Auth(init_data="user=%7B%7D&hash=bad")))
    assert e.value.status_code == 401
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.list_watches(route.Auth()))
    assert e.value.status_code == 401


def test_api_create_modes(api, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    body = dict(collection="myth masks", models=["Pink Crush", "Pink Crush", " "], markets=["Portals", "Nope"])
    w = asyncio.run(route.create_watch(route.NewWatch(mode="cheaper", **body)))
    assert (w["collection"], w["models"], w["markets"], w["price"]) == ("Myth Masks", ["Pink Crush"], ["Portals"], 11.8)
    w = asyncio.run(route.create_watch(route.NewWatch(mode="price", price=10.5, **body)))
    assert w["price"] == 10.5
    with pytest.raises(HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(mode="price", **body)))         # без цены
    with pytest.raises(HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(mode="any", collection="Myth Masks", markets=["Nope"])))
    items = asyncio.run(route.list_watches(route.Auth()))["items"]
    assert len(items) == 2
    asyncio.run(route.set_state(items[0]["id"], route.WatchState(active=False)))
    assert not asyncio.run(route.list_watches(route.Auth()))["items"][0]["active"]
    asyncio.run(route.delete_watch(items[0]["id"], route.Auth()))
    assert len(asyncio.run(route.list_watches(route.Auth()))["items"]) == 1


def test_same_watch_twice_is_one(db, monkeypatch):
    """12.12: повтор нажатия (сервер думал дольше, чем ждало приложение) — та же слежка, не вторая."""
    a = watches.add(7, "Resistance Dogs", [], [], ["GetGems"], "cheaper", 546.7302)
    b = watches.add(7, "Resistance Dogs", [], [], ["GetGems"], "cheaper", 546.7302)
    assert a["id"] == b["id"] and len(watches.of_user(7)) == 1
    assert watches.add(7, "Resistance Dogs", [], [], ["GetGems"], "cheaper", 500.0)["id"] != a["id"]   # другая цена
    assert watches.add(8, "Resistance Dogs", [], [], ["GetGems"], "cheaper", 546.7302)["id"] != a["id"]   # другой человек
    monkeypatch.setattr(watches, "DEDUP_SECONDS", -1)                  # прошло больше 2 минут — уже новая
    assert watches.add(7, "Resistance Dogs", [], [], ["GetGems"], "cheaper", 546.7302)["id"] != a["id"]


def test_api_cheaper_uses_price_from_app(api, monkeypatch):
    """«Дешевле, чем сейчас»: цена — та, что человек видел; сервер не грузит коллекцию."""
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    async def boom(*a):
        raise AssertionError("не должен искать сам")
    monkeypatch.setattr(route.watch_lots, "cheapest_now", boom)
    w = asyncio.run(route.create_watch(route.NewWatch(mode="cheaper", price=546.73, collection="Myth Masks", markets=["GetGems"])))
    assert w["price"] == 546.73


def test_api_cheaper_does_not_hang(api, monkeypatch):
    """Цены нет, а коллекция грузится долго — честный ответ «попробуйте через минуту», без слежки."""
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    monkeypatch.setattr(route, "CHEAPEST_WAIT", 0.05)
    async def slow(*a):
        await asyncio.sleep(5)
    monkeypatch.setattr(route.watch_lots, "cheapest_now", slow)
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.create_watch(route.NewWatch(mode="cheaper", collection="Myth Masks", markets=["GetGems"])))
    assert e.value.status_code == 503 and watches.of_user(7) == []


def test_clear_hits_hides_the_list_only(db):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0)
    hit = lambda n, t: watches.log_hits(w["id"], 7, [(f"Myth Mask #{n}", 11.0, "Portals", "https://x")], now=t)  # noqa: E731
    hit(1, 1000)
    watches.set_prefs(7, True, 22, 9, 120)
    watches.clear_hits(7, 1000, now=5000)
    assert watches.hits_of(7) == []
    assert watches.told_prices(w["id"], 0) == {"Myth Mask #1": 11.0}      # слежка помнит, о чём писала
    assert watches.prefs_of(7)["quiet_from"] == 22                         # тихие часы на месте
    hit(2, 2000)                                                           # новая находка — список снова есть
    assert [h["name"] for h in watches.hits_of(7)] == ["Myth Mask #2"]
    watches.clear_hits(7, 9e12, now=2500)                                  # время из будущего не прячет завтрашнее
    hit(3, 3000)
    assert [h["name"] for h in watches.hits_of(7)] == ["Myth Mask #3"]
    watches.log_hits(w["id"], 8, [("Myth Mask #4", 11.0, "Portals", "https://x")], now=1000)
    assert len(watches.hits_of(8)) == 1                                    # чужой список не тронут


def test_hits_and_week_report(db):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0, lang="ru")
    q = watches.add(7, "Plush Pepes", [], ["Black"], ["GetGems"], "tool", None, tool="black", params={"over": 20})
    watches.log_hits(w["id"], 7, [("Myth Mask #1", 11.0, "Portals", "https://x")], now=1000)
    h = watches.hits_of(7)
    assert h[0]["name"] == "Myth Mask #1" and h[0]["collection"] == "Myth Masks" and h[0]["tool"] == "sniper"
    watches.note_cheapest(q["id"], 41.0, now=1000)
    watches.note_cheapest(q["id"], 45.0, now=1100)          # дороже — не перезаписывает
    rep = {r["collection"]: r for r in watches.week_report(now=2000)[7]}
    assert rep["Myth Masks"]["hits"] == 1 and rep["Plush Pepes"]["week_min"] == 41.0
    assert watches.set_tool_active(7, "black", False) == 1 and len(watches.running()) == 1


def test_weekly_report_once_on_sunday(db, monkeypatch):
    watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0)
    sent = []

    async def fake_bot(method, payload):
        sent.append(payload["text"])
        return {"ok": True}
    monkeypatch.setattr(alert_send, "_bot", fake_bot)
    from datetime import datetime
    sunday_noon = datetime(2026, 12, 13, 13, 0, tzinfo=watcher.KYIV).timestamp()   # воскресенье, 13:00
    monday = sunday_noon + 86400
    assert asyncio.run(watcher.weekly_report(monday)) == 0
    assert asyncio.run(watcher.weekly_report(sunday_noon)) == 1
    assert asyncio.run(watcher.weekly_report(sunday_noon + 600)) == 0       # раз в неделю
    assert "Myth Masks" in sent[0]


def test_api_tool_watch(api, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    w = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="model",
                                                      params={"under": "20%", "minLots": "Any"})))
    assert (w["tool"], w["mode"], w["params"]) == ("model", "tool", {"under": 20})      # 13.12: без «Any»
    b = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="black",
                                                      backdrops=["Onyx Black", "Amber"], params={"under": 99})))
    assert b["backdrops"] == ["Onyx Black"] and b["params"] == {"under": 15}
    with pytest.raises(HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks")))     # поиск без режима
    asyncio.run(route.tool_state(route.ToolState(tool="model", active=False)))
    states = {x["tool"]: x["active"] for x in asyncio.run(route.list_watches(route.Auth()))["items"]}
    assert states == {"model": False, "black": True}


def test_fast_tool_intervals():
    def g(*tools):
        return [{"tool": t} for t in tools]
    # 2 коллекции с быстрыми инструментами — обе раз в 10 с (бюджет 120 / 5 мин)
    assert watcher.intervals({"A": g("sniper"), "B": g("model")}) == {"A": 10, "B": 10}
    # 5 быстрых: трём хватает на 10 с, четвёртой — 15 с, пятой — обычные 30 с; первыми — где больше слежек
    five = {"A": g("sniper"), "B": g("sniper", "sniper"), "C": g("black"), "D": g("model"), "E": g("sniper")}
    iv = watcher.intervals(five)
    assert iv["B"] == 10 and sorted(iv.values()) == [10, 10, 10, 15, 30]
    # медленный инструмент — обычные 30 с
    assert watcher.intervals({"A": g("dip")}) == {"A": 30}
    # коллекций больше, чем бюджет даже на 30 с — все поровну реже
    many = {str(i): g("sniper") for i in range(13)}
    assert set(watcher.intervals(many).values()) == {32.5}


def test_rares_and_numbers_tools(make_listing):
    from watch_match import special_number
    lots = [lot(make_listing, "a", "10"), lot(make_listing, "b", "10.2"), lot(make_listing, "c", "10.5"),
            lot(make_listing, "r1", "12", model="Dark Knight"), lot(make_listing, "r2", "20", model="Dark Knight"),
            lot(make_listing, "cr", "13", model="Glitch"), lot(make_listing, "cr2", "30", model="Glitch")]
    idx = LotIndex(lots, {"Pink Crush": "3%", "Dark Knight": "0.1%", "Glitch": "Rare"})
    rw = W(tool="rares", mode="tool", params={"rarity_max": 1.0, "crafted": False, "over": 30})
    # 12 ≤ 10.5×1.3 и на 40 % дешевле другого Dark Knight (20); 20 — дорого
    assert [x.nft_address for x in matching(rw, idx)[0]] == ["r1"]
    cw = {**rw, "params": {"crafted": True, "over": 30}}
    assert [x.nft_address for x in matching(cw, idx)[0]] == ["cr"]
    # слежки, где редкости выбраны на круге (12.12, до автоматики) — сверяем ровно их
    pick = {**rw, "params": {"rarities": ["0.1%", "Rare"], "over": 30}}
    assert sorted(x.nft_address for x in matching(pick, idx)[0]) == ["cr", "r1"]
    # 12.12: две самые редкие категории по проценту — сами; крафтовые («Rare») — не проценты, не в счёт
    idx3 = LotIndex(lots, {"Pink Crush": "3%", "Dark Knight": "0.1%", "Glitch": "Rare", "Blue": "0.5%", "Red": "0.5%"})
    assert idx3.rarest(2) == {"0.1%", "0.5%"} and idx3.rarest(1) == {"0.1%"}
    auto = {**rw, "params": {"auto": 2, "over": 30}}
    assert [x.nft_address for x in matching(auto, idx3)[0]] == ["r1"]
    # 13.12: реже 3 % — иначе не «редкая» (Intelligence Cups: 16.7 % и 33.3 %); 2 % — уже редкая
    assert LotIndex(lots, {"Gold": "16.7%", "Silver": "33.3%"}).rarest(2) == set()
    assert LotIndex(lots, {"A": "2%", "B": "2.5%", "C": "3%", "D": "5%"}).rarest(2) == {"2%", "2.5%"}
    # 13.12: редкая модель, которая стоит как обычные (Lol Pops), — не находка
    flat = [lot(make_listing, "a", "7"), lot(make_listing, "b", "7"), lot(make_listing, "c", "7"),
            lot(make_listing, "i1", "7", model="Icicle"), lot(make_listing, "i2", "7.2", model="Icicle")]
    assert matching(auto, LotIndex(flat, {"Icicle": "0.5%", "Pink Crush": "3%"}))[0] == []
    ctx = context(auto, idx3.by_model["Dark Knight"][0], idx3)
    assert ctx["vs_model"][1] == Decimal("20") and ctx["rarity"] == "0.1%" and "vs_floor" in ctx
    assert special_number(7, ["#1–#100"]) and special_number(777, ["777-style"]) and special_number(5000, ["Round 1000s"])
    assert special_number(1221, ["Mirror 1221"]) and not special_number(1111, ["Mirror 1221"])
    # 13.12: две одинаковые половинки; 70007 — зеркальный
    assert special_number(301301, ["Double 301301"]) and special_number(218218, ["Double 301301"])
    assert special_number(4545, ["Double 301301"]) and not special_number(301302, ["Double 301301"])
    assert not special_number(1111, ["Double 301301"]) and not special_number(30130, ["Double 301301"])
    assert special_number(70007, ["Mirror 1221"])
    assert not special_number(1234, ["#1–#100", "777-style", "Round 1000s", "Mirror 1221"])
    assert not special_number(7, ["#1–#100"], small_collection=True)
    nums = [make_listing(uid=f"x:{n}", nft_address=str(n), name=f"Bonded Ring #{n}", price_ton=Decimal(p))
            for n, p in ((777, "20"), (778, "5"), (42, "30"), (3000, "9"), (7, "1"))]
    nw = W(tool="numbers", mode="tool", params={"patterns": ["777-style", "#1–#100", "Round 1000s"], "max_price": 25})
    assert [x.nft_address for x in matching(nw, LotIndex(nums))[0]] == ["7", "3000", "777"]
    # маленькая коллекция (номера не больше 1000): «#1–#100» там почти все — не считаем
    small = [n for n in nums if n.nft_address != "3000"]
    assert [x.nft_address for x in matching(nw, LotIndex(small))[0]] == ["777"]


def test_floor_break_event():
    pts = [(0, Decimal("10")), (1200, Decimal("10.2")), (2400, Decimal("9.6")), (3440, Decimal("9.1")), (3500, Decimal("9.0"))]
    peak, cur = watcher.dip_event(pts, 3600, 10, 3500)
    assert (peak, cur) == (Decimal("10.2"), Decimal("9.0"))                 # −11.8 %, и минутой раньше −10.8 %
    assert watcher.dip_event(pts, 3600, 20, 3500) is None
    assert watcher.dip_event(pts[-2:], 3600, 10, 3500) is None              # истории меньше половины окна
    # 13.12: один дешёвый лот на минуту (флор — самый дешёвый лот) — не тревога: падение должно продержаться
    flash = [(0, Decimal("10")), (1200, Decimal("10.2")), (2400, Decimal("10.1")), (3500, Decimal("8"))]
    assert watcher.dip_event(flash, 3600, 10, 3500) is None


def test_floor_history_survives_restart(db, monkeypatch):
    """12.12: история флора — в базе; после перезапуска Floor drop видит падение сразу."""
    monkeypatch.setattr(floor_drop, "_floors", {})
    for ts, f in ((1000, "10"), (1030, "9.9"), (1100, "10.2"), (2300, "9.6"), (3300, "9.1"), (3400, "9.0")):
        if watcher._note_floor("Plush Pepes", Decimal(f), ts):
            watches.floor_add("Plush Pepes", float(f), ts)
    assert len(watches.floors_since(0)["Plush Pepes"]) == 5            # 1030 — раньше минуты, пропущен
    monkeypatch.setattr(floor_drop, "_floors", {})                         # «перезапуск»: память пуста
    assert watcher.load_floors(now=3400) == 1
    assert watcher.dip_event(floor_drop._floors["Plush Pepes"], 3600, 10, 3400) == (Decimal("10.2"), Decimal("9"))
    watches.prune(now=1100 + watches.FLOOR_KEEP + 1)                    # старше суток — удаляется
    assert [ts for ts, _ in watches.floors_since(0)["Plush Pepes"]] == [2300, 3300, 3400]


def test_api_rares_auto(api, monkeypatch):
    """12.12: Rares сам берёт две самые редкие категории — из приложения приходит только «не дороже флора на»."""
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    w = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="rares", params={"over": "60%"})))
    assert w["params"] == {"auto": 2, "over": 60}
    old = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="rares", params={"over": "10%"})))
    assert old["params"] == {"auto": 2, "over": 40}                    # 13.12: +10 % больше нет — по умолчанию +40 %


def test_api_new_tools(api, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    n = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="numbers",
                                                      params={"patterns": ["777-style", "bogus"], "maxPrice": "25,5"})))
    assert n["params"] == {"patterns": ["777-style"], "max_price": 25.5}
    with pytest.raises(HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="numbers", params={})))
    d = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="dip",
                                                      params={"drop": "20%", "window": "15 min"})))
    assert d["params"] == {"drop": 20, "window": 900}
    r = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="rares",
                                                      params={"rarity": "≤ 0.5%", "over": "50%"})))
    assert r["params"] == {"rarity_max": 0.5, "crafted": False, "over": 50}


def test_pass_does_not_wait_for_a_collection_without_copy(monkeypatch):
    """13.12: новая слежка на огромной коллекции без копии держала весь проход — теперь пропуск + загрузка в фоне."""
    import asyncio as aio
    started, checked = [], []

    async def no_copy(name):
        return name != "Lol Pops"
    monkeypatch.setattr(watcher.orchestrator, "has_copy", no_copy)
    monkeypatch.setattr(watcher.orchestrator, "prefetch", lambda name: started.append(name))

    async def collection(name, group, cache, now, fresh_page=True):
        checked.append(name)
        return []
    monkeypatch.setattr(watcher, "_collection", collection)
    monkeypatch.setattr(watcher.watches, "running", lambda now: [
        {**W(id=1, collection="Lol Pops"), "tool": "sniper"}, {**W(id=2, collection="Myth Masks"), "tool": "sniper"}])

    async def beat(names):
        return None
    monkeypatch.setattr(watcher, "_heartbeat", beat)
    monkeypatch.setattr(watcher, "_checked", {})
    aio.run(watcher.check_once())
    assert started == ["Lol Pops"] and checked == ["Myth Masks"]


def test_new_rares_and_black_messages(make_listing):
    """13.12: Rares — редкость, насколько дешевле своей модели и насколько близко к флору;
    Black hunter — насколько дешевле других чёрных."""
    lots = [lot(make_listing, "a", "42.6"), lot(make_listing, "b", "42.6"), lot(make_listing, "c", "42.6"),
            lot(make_listing, "k", "55", model="Clockwork"), lot(make_listing, "k2", "100", model="Clockwork")]
    idx = LotIndex(lots, {"Clockwork": "0.5%", "Pink Crush": "3%"})
    rw = {**W(tool="rares", mode="tool", params={"auto": 2, "over": 30}), "lang": "ru", "collection": "Electric Skulls"}
    k = idx.by_model["Clockwork"][0]
    cap = watcher._caption(rw, [k], idx=idx)
    assert "редкость 0.5%" in cap and "−45.0% от флора модели 100" in cap.replace("-", "−")
    assert "+29.1% от флора коллекции 42.6" in cap
    big, what = watcher._headline(rw, k, context(rw, k, idx))
    assert big == "−45.0%" and what == "редкость 0.5% · от флора модели 100 GRAM"
    blacks = [lot(make_listing, n, p, bg="Black") for n, p in (("x", "28"), ("y", "33.1"), ("z", "34"), ("q", "40"))]
    bidx = LotIndex(blacks)
    bw = {**W(tool="black", mode="tool", backdrops=[], params={"under": 15}), "lang": "ru"}
    cap = watcher._caption(bw, [bidx.lots[0]], idx=bidx)
    assert "−15.4% от других Black 33.1" in cap.replace("-", "−")


def test_stale_telegram_lot_waits(make_listing):
    """13.12: лот маркета Telegram без /nft-проверки пишем только из свежего ответа маркета."""
    import time as _t
    fresh = lot(make_listing, "f", "9", market=Marketplace.TELEGRAM)
    old = make_listing(**{**vars(lot(make_listing, "o", "9", market=Marketplace.TELEGRAM)),
                          "fetched_at": _t.time() - 3600})
    ok, failed, later = asyncio.run(watcher._verify(W(), [fresh, old], LotIndex([fresh, old]), {}))
    assert [x.nft_address for x in ok] == ["f"] and [x.nft_address for x in later] == ["o"] and not failed


def test_api_under_model_keeps_models(api, monkeypatch):
    """13.12: в Under model можно выбрать модели (как в Search); пусто — все модели."""
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    w = asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="model", models=["Pink Crush"],
                                                      backdrops=["Black"], params={"under": "20%"})))
    assert w["models"] == ["Pink Crush"] and w["backdrops"] == [] and w["params"] == {"under": 20}


def test_edit_changes_the_same_watch(tmp_path, monkeypatch):
    """EDIT в карточке инструмента (14.12): меняет эту же слежку, а не создаёт вторую."""
    from routes import watches as route
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "e.db"))
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 9, raising=False)

    async def canon(name):
        return name
    monkeypatch.setattr(route.catalog, "canon_collection", canon)
    a = asyncio.run(route.create_watch(route.NewWatch(collection="Plush Pepes", tool="model", params={"under": "10%"})))
    watches.remember(a["id"], {"x": 1.0}, {}, 1.0)
    b = asyncio.run(route.update_watch(a["id"], route.NewWatch(collection="Plush Pepes", tool="model", models=["Eggplant"], params={"under": "20%"})))
    assert b["id"] == a["id"] and b["params"] == {"under": 20} and b["models"] == ["Eggplant"]
    assert len(watches.of_user(9)) == 1 and watches.lots_of(a["id"])            # та же коллекция — память цела
    c = asyncio.run(route.update_watch(a["id"], route.NewWatch(collection="Lol Pops", tool="model", params={"under": "20%"})))
    assert c["collection"] == "Lol Pops" and watches.lots_of(a["id"]) == {}      # другая — память старой не нужна
    with pytest.raises(route.HTTPException):                                     # инструмент не меняется
        asyncio.run(route.update_watch(a["id"], route.NewWatch(collection="Lol Pops", tool="black")))


def test_new_watches_per_hour_are_capped(tmp_path, monkeypatch):
    """Шаг 3 (14.12): создавать слежки по кругу нельзя — не больше SETUPS_PER_HOUR в час."""
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "c.db"))
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 9, raising=False)
    monkeypatch.setattr(route, "SETUPS_PER_HOUR", 2)
    monkeypatch.setattr(watches, "DEDUP_SECONDS", -1)

    class R:
        n = 0
        async def incr(self, k):
            R.n += 1
            return R.n
        async def expire(self, k, t): pass
    monkeypatch.setattr(route, "redis", R())

    async def canon(name):
        return name
    monkeypatch.setattr(route.catalog, "canon_collection", canon)
    body = route.NewWatch(collection="Plush Pepes", tool="model", params={"under": "10%"})
    asyncio.run(route.create_watch(body))
    asyncio.run(route.create_watch(body))
    with pytest.raises(route.HTTPException) as e:
        asyncio.run(route.create_watch(body))
    assert e.value.status_code == 429



def test_one_lot_one_message_per_person():
    """Шаг 4 (14.12): лот нашли две слежки одного человека — пишет одна, вторая называется в подписи."""
    from types import SimpleNamespace as NS
    lot_a, lot_b = NS(nft_address="a"), NS(nft_address="b")
    p1 = watcher.Plan(w={"user_id": 7, "tool": "sniper"}, idx=None, first=False, found=[], ok=[lot_a])
    p2 = watcher.Plan(w={"user_id": 7, "tool": "model"}, idx=None, first=False, found=[], ok=[lot_a, lot_b])
    p3 = watcher.Plan(w={"user_id": 8, "tool": "model"}, idx=None, first=False, found=[], ok=[lot_a])
    also = watcher.merge_by_user([p1, p2, p3])
    assert p1.ok == [lot_a] and p2.ok == [lot_b] and p2.shared == [lot_a]
    assert p3.ok == [lot_a]                                  # другой человек — своё сообщение
    assert also == {(7, "a"): ["model"]}


def test_woken_collection_is_checked_now_without_a_new_first_page(monkeypatch):
    """Шаг 5 (14.12): лента разбудила коллекцию — её проверяем сразу, но первую страницу не запрашиваем."""
    checked = []

    async def collection(name, group, cache, now, fresh_page=True):
        checked.append((name, fresh_page))
        return []

    class R:
        async def spop(self, k, n):
            return ["Myth Masks"]
    monkeypatch.setattr(watcher, "_collection", collection)
    monkeypatch.setattr(watcher, "redis", R())
    monkeypatch.setattr(watcher.watches, "running", lambda now: [{**W(id=1, collection="Myth Masks"), "tool": "sniper"}])
    monkeypatch.setattr(watcher, "intervals", lambda groups, act=None: {n: 999 for n in groups})   # по расписанию — не пора
    monkeypatch.setattr(watcher, "_checked", {"Myth Masks": watcher.time.monotonic()})

    async def beat(names):
        return None
    monkeypatch.setattr(watcher, "_heartbeat", beat)

    async def nothing(by_col):
        return None
    monkeypatch.setattr(watcher, "_refresh_due", nothing)
    monkeypatch.setattr(watcher, "_woke", {})
    asyncio.run(watcher.check_once())
    assert checked == [("Myth Masks", False)]


def test_woken_too_often_waits_its_turn(monkeypatch):
    """15.12: лента Portals будит почти каждую секунду — одну коллекцию по сигналу не чаще WAKE_GAP;
    ранний сигнал не теряется, а возвращается в очередь."""
    checked, back = [], []

    async def collection(name, group, cache, now, fresh_page=True):
        checked.append(name)
        return []

    class R:
        async def spop(self, k, n):
            return ["Myth Masks"]

        async def sadd(self, k, *v):
            back.extend(v)
    monkeypatch.setattr(watcher, "_collection", collection)
    monkeypatch.setattr(watcher, "redis", R())
    monkeypatch.setattr(watcher.watches, "running", lambda now: [{**W(id=1, collection="Myth Masks"), "tool": "sniper"}])
    monkeypatch.setattr(watcher, "intervals", lambda groups, act=None: {n: 999 for n in groups})
    monkeypatch.setattr(watcher, "_checked", {"Myth Masks": watcher.time.monotonic()})
    monkeypatch.setattr(watcher, "_woke", {})

    async def nothing(*a):
        return None
    monkeypatch.setattr(watcher, "_heartbeat", nothing)
    monkeypatch.setattr(watcher, "_refresh_due", nothing)
    asyncio.run(watcher.check_once())
    asyncio.run(watcher.check_once())                        # сразу ещё сигнал — рано
    assert checked == ["Myth Masks"] and back == ["Myth Masks"]


def test_busy_collections_get_more_of_the_first_page_budget():
    """Шаг 8 (14.12): бюджета не хватает всем — живые коллекции (больше событий) проверяются чаще тихих."""
    many = {str(i): [{"tool": "sniper"}] for i in range(13)}
    iv = watcher.intervals(many, {"0": 100})
    assert iv["0"] == watcher.SLOW_EVERY and iv["1"] > 32.5            # живой — чаще, тихие — немного реже
    assert all(iv[n] <= watcher.MAX_CHECK_EVERY for n in many)
    # бюджет не превышен: запросов за 5 минут не больше FP_PER_5MIN
    assert sum(300 / t for t in iv.values()) <= watcher.FP_PER_5MIN + 1e-6


def test_lot_buttons_mute_and_target(tmp_path, monkeypatch, make_listing):
    """Шаг 9 (14.12): «Не интересно» — о лоте больше не пишем; «TARGET» — цель на этот подарок, одна."""
    from bot import watch_buttons as wb
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "b.db"))
    w = watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "price", 12.0)
    assert watches.mute_lot(w["id"], 7, "a") and not watches.mute_lot(w["id"], 8, "a")       # чужую слежку не тронуть
    found = [lot(make_listing, "a", "5")]
    assert watcher.candidates(w, found, watches.lots_of(w["id"]), False, 0.0) == []           # подешевел — всё равно молчим
    info = {"addr": "a", "name": "Myth Mask #7", "collection": "Myth Masks", "model": "Pink Crush", "backdrop": None}
    assert wb._target_for(7, info, "ru") == "targeted"
    assert wb._target_for(7, info, "ru") == "targeted"                                        # второй раз — та же цель
    assert [x["tool"] for x in watches.of_user(7)].count("target") == 1



def test_target_button_respects_the_limit_of_five(tmp_path, monkeypatch):
    """14.12: TARGET из сообщения — такая же слежка, как в приложении: при 5 слежках шестую не ставим."""
    from bot import watch_buttons as wb
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "f.db"))
    for i in range(watches.MAX_PER_USER):
        watches.add(7, f"Col {i}", [], [], list(watches.MARKETS), "any", None)
    info = {"addr": "a", "name": "Myth Mask #7", "collection": "Myth Masks", "model": "Pink Crush", "backdrop": None}
    assert wb._target_for(7, info, "ru") == "target_full"
    assert len(watches.of_user(7)) == watches.MAX_PER_USER                    # шестая не появилась
    watches.set_active(watches.of_user(7)[0]["id"], 7, False)                # выключенная тоже занимает место
    assert wb._target_for(7, info, "ru") == "target_full"


def test_open_in_overwatch_points_at_the_lot(tmp_path, monkeypatch, make_listing):
    """14.12: «Открыть в Overwatch» под лотом открывает сам лот (startapp=l<ref>, GET /lot/<ref>)."""
    import alert_compose
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "l.db"))
    a = lot(make_listing, "a", "5")
    kb = alert_compose._buttons({**W(), "lang": "en"}, a)["inline_keyboard"]
    ref = alert_compose.lot_ref("a")
    assert kb[0][1]["url"].startswith("https://t.me/") and f"startapp=l{ref}" in kb[0][1]["url"]
    assert f"startapp=w{W()['id']}" in alert_compose._buttons({**W(), "lang": "en"}, None)["inline_keyboard"][0][0]["url"]
    import alert_send
    asyncio.run(alert_send.remember_lot(a, "Myth Masks"))
    got = asyncio.run(route.lot_by_ref(ref))
    assert got["addr"] == "a" and got["collection"] == "Myth Masks" and got["model"] == a.model
    with pytest.raises(route.HTTPException):
        asyncio.run(route.lot_by_ref("../etc"))



def test_eye_stays_when_stop_rebuilds_the_buttons():
    """15.12: «Остановить» перестраивает кнопки (первый ряд + новый) — «👁 Показать подарок» остаётся."""
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    from bot import watch_buttons as wb
    eye = InlineKeyboardButton("👁 Show gift", url="https://t.me/nft/MythMask-1")
    markup = InlineKeyboardMarkup([[InlineKeyboardButton("Open lot ↗", url="https://x")],
                                   [InlineKeyboardButton("🔴 TARGET", callback_data="w:t:1:abcdefabcdef"),
                                    InlineKeyboardButton("Stop", callback_data="w:s:1")], [eye]])
    assert wb._eye(markup) == [eye] and wb._eye(None) == []



def test_rarity_tiers_in_every_message(make_listing):
    """15.12 (владелец): у модели — её редкость, внизу — все проценты редкости коллекции, процент лота в скобках."""
    import alert_compose
    rarity = {"Pink Crush": "2%", "A": "1%", "B": "3%", "C": "2%", "Crafted": "Rare", "__total": "9"}
    assert alert_compose.rarity_bits(rarity, "Pink Crush") == ("2%", "1% · (<b>2%</b>) · 3%")
    assert alert_compose.rarity_bits(rarity, "Crafted") == ("", "")          # крафтовая — без процентов
    assert alert_compose.rarity_bits({}, "Pink Crush") == ("", "")
    a = lot(make_listing, "a", "9.0")
    idx = LotIndex([a, lot(make_listing, "b", "10"), lot(make_listing, "c", "11")], rarity)
    cap = watcher._caption({**W(tool="model"), "lang": "ru"}, [a], idx=idx)
    assert "<b>Pink Crush</b> · 2% · Black" in cap and "Редкость моделей" not in cap      # список — только у Rares
    rares = watcher._caption({**W(tool="rares", params={"auto": 2}), "lang": "ru"}, [a], idx=idx)
    assert "Редкость моделей:\n1% · (<b>2%</b>) · 3%" in rares


def test_nap_wakes_only_for_watched_collections(monkeypatch):
    class R:
        names = {"Lol Pops"}

        async def smembers(self, k):
            return self.names

    async def tick(_):
        clock[0] += 1
    clock = [100.0]
    monkeypatch.setattr(watcher, "redis", R())
    monkeypatch.setattr(watcher.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(watcher.asyncio, "sleep", tick)
    monkeypatch.setattr(watcher, "_watched", {"Myth Masks"})
    monkeypatch.setattr(watcher, "_woke", {})

    def nap():
        t = clock[0]
        asyncio.run(watcher._nap(5))
        return clock[0] - t
    assert nap() == 5                       # за Lol Pops никто не следит — спим до конца
    R.names = {"Lol Pops", "Myth Masks"}
    assert nap() == 1
    watcher._woke["Myth Masks"] = clock[0]   # только что проверяли — раньше WAKE_GAP не будим
    assert nap() == 2


def test_wrong_price_in_copy_is_not_a_price_drop(fake_watch_env, make_listing, monkeypatch):
    """24.12.2026: в копии лот стоил 290, на деле 305 — и о нём писали каждые 10 минут как о подешевевшем."""
    st, clock = fake_watch_env, [time.time()]
    monkeypatch.setattr(watcher.time, "time", lambda: clock[0])
    monkeypatch.setattr(watcher, "_wrong_price", {})
    asked = []

    async def verify(w, lots, idx, cache):
        asked.extend(lots)
        return [watcher.replace(x, price_ton=Decimal(st["prices"]["b"])) for x in lots], [], []
    monkeypatch.setattr(watcher, "_verify", verify)
    watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "price", 400.0)
    asyncio.run(watcher.check_once())                                     # первый проход — только запомнить
    st["lots"], st["prices"]["b"] = [lot(make_listing, "b", "290")], "305"
    for n in range(4):
        asyncio.run(watcher.check_once())
        clock[0] += 60 if n < 1 else 700
    assert st["sent"] == [["b"]]                                          # одно сообщение, а не четыре
    asked.clear()
    asyncio.run(watcher.check_once())
    clock[0] += 60
    asyncio.run(watcher.check_once())
    assert len(asked) == 1                                                # и не перепроверяем каждый проход
    st["lots"], st["prices"]["b"] = [lot(make_listing, "b", "280")], "280"
    clock[0] += 700
    asyncio.run(watcher.check_once())
    assert st["sent"] == [["b"], ["b"]]                                   # подешевел по-настоящему — пишем


def test_one_gift_from_other_market_is_not_news(fake_watch_env, make_listing, monkeypatch):
    """24.12.2026: Loot Bag #9671 за 300 пришёл трижды — с Telegram, GetGems и Fragment."""
    st = fake_watch_env
    monkeypatch.setattr(watcher, "_wrong_price", {})
    monkeypatch.setattr(watcher, "VERIFIED", set())
    monkeypatch.setattr(watcher.sources, "checker_for", lambda m: None)
    watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "price", 400.0)
    asyncio.run(watcher.check_once())

    def gift(addr, price, market):
        return make_listing(nft_address=addr, name="Myth Mask #5", price_ton=Decimal(price), marketplace=market,
                            price_nano=int(Decimal(price) * 10**9))
    for lots in ([gift("a", "300", Marketplace.GETGEMS)], [gift("b", "300", Marketplace.FRAGMENT)],
                 [gift("c", "299", Marketplace.MRKT)], [gift("d", "280", Marketplace.PORTALS)]):
        st["lots"] = lots
        asyncio.run(watcher.check_once())
    assert st["sent"] == [["a"], ["d"]]                      # та же цена — молчим, заметно дешевле — пишем


def test_hits_remember_tool_after_watch_is_deleted(db):
    w = watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "tool", None, tool="rares")
    watches.log_hits(w["id"], 7, [("Myth Mask #1", 11.0, "Portals", "https://x")])
    watches.delete(w["id"], 7)
    assert watches.hits_by_tool(0) == {"rares": 1} and watches.hits_of(7)[0]["tool"] == "rares"


def test_old_hits_get_tool_from_watch(tmp_path):
    """База до 24.12.2026: колонки tool в истории нет."""
    import sqlite3
    p = str(tmp_path / "old.db")
    w = watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "tool", None, tool="model", path=p)
    con = sqlite3.connect(p)
    con.execute("ALTER TABLE watch_hits DROP COLUMN tool")
    con.executemany("INSERT INTO watch_hits (watch_id, user_id, t) VALUES (?, 7, 1)", [(w["id"],), (999,)])
    con.commit()
    con.close()
    assert watches.hits_by_tool(0, path=p) == {"model": 1, "?": 1}


def _arb(make_listing, own, elsewhere=("12", "12", "12")):
    def one(i, price, market):
        return make_listing(nft_address=f"{market.value}{i}", name=f"Myth Mask #{market.value}{i}", model="Zorro",
                            price_ton=Decimal(price), marketplace=market)
    lots = [one(i, p, Marketplace.TELEGRAM) for i, p in enumerate(own)] + [one(i, p, Marketplace.PORTALS) for i, p in enumerate(elsewhere)]
    w = {"tool": "arb", "models": [], "backdrops": [], "markets": ["Telegram"], "mode": "tool", "price": None, "params": {"gap": 8}}
    return [str(x.price_ton) for x in matching(w, LotIndex(lots))[0]]


def test_arbitrage_skips_usual_gap(make_listing):
    assert _arb(make_listing, ["10"]) == ["10"]
    assert _arb(make_listing, ["9", "10"]) == ["9"]                     # о модели — один, самый дешёвый лот
    assert _arb(make_listing, ["10", "10.1", "10.2", "10.3"]) == []       # такая цена там обычна
    assert _arb(make_listing, ["8", "10.1", "10.2", "10.3"]) == ["8"]     # но этот дешевле и обычной


def test_under_model_by_backdrop(make_listing, api, monkeypatch):
    """27.12, просьба пользователя: «выбирать ещё фон без определённой модели»."""
    lots = [lot(make_listing, "a", "20", bg="Sapphire", model="Night Owl"), lot(make_listing, "b", "25", bg="Sapphire"),
            lot(make_listing, "c", "26", bg="Sapphire"), lot(make_listing, "d", "27", bg="Sapphire"),
            lot(make_listing, "k", "8", bg="Amber"), lot(make_listing, "l", "10", bg="Amber"),
            lot(make_listing, "m", "10", bg="Amber"), lot(make_listing, "n", "11", bg="Amber"),
            lot(make_listing, "x", "1", bg="Black"), lot(make_listing, "y", "9", bg="Black")]      # чёрных мало — не с чем сравнить
    idx = LotIndex(lots)
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)

    def new(**kw):
        return asyncio.run(route.create_watch(route.NewWatch(collection="Myth Masks", tool="model", models=["Night Owl"], **kw)))
    any_bg = new(params={"by": "backdrop", "under": "20%"})
    one = new(params={"by": "backdrop", "under": "20%"}, backdrops=["Sapphire"])
    old = new(params={"by": "model", "under": "20%"}, backdrops=["Sapphire"])
    assert (any_bg["models"], any_bg["backdrops"], any_bg["params"]) == ([], [], {"under": 20, "by": "backdrop"})
    assert (one["models"], one["backdrops"]) == ([], ["Sapphire"]) and any_bg["id"] != one["id"]
    assert (old["models"], old["backdrops"], old["params"]) == (["Night Owl"], [], {"under": 20})      # как раньше

    def ids(w):
        return [x.nft_address for x in matching(w, idx)[0]]
    assert ids(any_bg) == ["k", "a"] and ids(one) == ["a"]
    assert ids({**one, "backdrops": ["Amber"]}) == ["k"]
    assert ids({**any_bg, "params": {"under": 30, "by": "backdrop"}}) == []
    ru = {**one, "lang": "ru"}
    cap = watcher._caption(ru, [lots[0]], idx=idx).replace("-", "−")
    assert "−20.0% от других Sapphire 25" in cap and "модел" not in cap.split("Sapphire 25")[0].split("−20.0%")[1]
    assert watcher._headline(ru, lots[0], context(ru, lots[0], idx))[0] == "−20.0%"
    assert alert_compose._criterion(ru, idx) == "дешевле других на том же фоне"
