"""TARGET на сервере: проверка цели и сообщения (target_watch.py), 14.12.2026."""
import asyncio
from decimal import Decimal as D

import pytest

import target_watch as tw
import watches
from models import Marketplace

NAME = "Hoarse Horse #2546"


@pytest.fixture
def env(tmp_path, monkeypatch, make_listing):
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "w.db"))
    sent = []

    async def photo(payload, card):
        sent.append(payload["caption"])
        return {"ok": True}

    async def bot(method, payload):
        # 15.12 (вариант B): цель — текстом с превью подарка от Telegram
        assert method == "sendMessage" and payload["link_preview_options"]["url"].startswith("https://t.me/nft/")
        sent.append(payload["text"])
        return {"ok": True}

    async def no_tg(w, col_addr):
        return []

    async def no_pending(redis, name):
        return {}, {}

    hidden = set()

    async def hidden_set(redis):
        return hidden

    async def no_image(url):
        return None

    monkeypatch.setattr(tw.alert_send, "_bot_photo", photo)
    monkeypatch.setattr(tw.alert_send, "_bot", bot)
    monkeypatch.setattr(tw.watch_lots, "_telegram", no_tg)
    monkeypatch.setattr(tw.events, "pending", no_pending)
    monkeypatch.setattr(tw, "hidden_set", hidden_set)
    monkeypatch.setattr(tw.alertcard, "gift_image", no_image)
    monkeypatch.setattr(tw, "_fast_due", lambda wid, now: False)    # прямая проверка — в своём тесте
    w = watches.add(7, "Hoarse Horses", ["Kintsugi"], ["Carrot Juice"], list(watches.MARKETS), "tool", None,
                    tool="target", params={"name": NAME, "addr": "a1", "events": ["drop", "rise", "move", "gone", "back"]}, lang="ru")

    def lot(price, market=Marketplace.MRKT):
        return make_listing(name=NAME, nft_address="a1", price_ton=D(price), marketplace=market, model="Kintsugi")

    verified = []

    async def verify(found):
        verified.append(found[0].price_ton)
        return found, [], []

    def run(lots):
        asyncio.run(tw.check(w, "Hoarse Horses", lots, "EQcol", verify, 1000.0))

    return type("Env", (), {"w": w, "sent": sent, "lot": staticmethod(lot), "run": staticmethod(run),
                            "hidden": hidden, "verified": verified})


def test_first_check_is_silent_then_price_cut_is_reported(env):
    env.run([env.lot("142.19")])
    assert env.sent == [] and env.verified == []                  # первая проверка — только запомнили
    env.run([env.lot("135")])
    assert env.verified == [D("135")]                             # перед сообщением лот проверен
    assert len(env.sent) == 1 and "TARGET" in env.sent[0] and "Подешевел: 142.19 → 135" in env.sent[0]
    env.run([env.lot("135")])
    assert len(env.sent) == 1                                     # ничего не изменилось — тишина


def test_sold_is_reported_and_target_keeps_waiting(env):
    env.run([env.lot("142")])
    env.hidden.add("s:a1:141.5")
    env.run([])
    assert "Продан за 141.5 GRAM" in env.sent[-1]
    assert watches.get(env.w["id"]) is not None                   # цель осталась — ждём
    env.hidden.clear()
    env.run([env.lot("150", Marketplace.PORTALS)])
    assert "Снова в продаже: 150" in env.sent[-1]


def test_burned_removes_the_target(env):
    env.run([env.lot("142")])
    env.hidden.add("b:a1")
    env.run([])
    assert "Сожжён" in env.sent[-1] and watches.get(env.w["id"]) is None


def test_route_creates_one_target_per_gift(tmp_path, monkeypatch):
    from routes import watches as route
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "r.db"))
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 9, raising=False)

    async def canon(name):
        return name
    monkeypatch.setattr(route.catalog, "canon_collection", canon)
    body = route.NewWatch(collection="Hoarse Horses", tool="target", models=["Kintsugi", "x"], backdrops=["Carrot Juice"],
                          params={"name": NAME, "addr": "a1", "events": ["drop", "nope"], "under": "130,5"})
    a = asyncio.run(route.create_watch(body))
    assert a["tool"] == "target" and a["models"] == ["Kintsugi"]
    assert a["params"] == {"name": NAME, "addr": "a1", "events": ["drop"], "under": 130.5}
    assert asyncio.run(route.create_watch(body))["id"] == a["id"]          # та же цель — не вторая слежка
    with pytest.raises(route.HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(collection="Hoarse Horses", tool="target", params={"name": "no number"})))




def test_direct_check_sees_price_and_removal_between_copies(env, monkeypatch):
    """Шаг 6 (14.12): дорогой лот не попал в копию — цель всё равно видит новую цену и снятие сама."""
    answers = iter(["130", None])

    class Checker:
        async def check(self, lot):
            return next(answers)
    monkeypatch.setattr(tw, "_fast_due", lambda wid, now: True)
    monkeypatch.setattr(tw.sources, "checker_for", lambda market: Checker())
    env.run([env.lot("142")])                       # запомнили (первая проверка — без прямой)
    env.run([])                                     # в копии лота нет, а напрямую — 130
    assert "Подешевел: 142 → 130" in env.sent[-1] and env.verified == []   # прямой ответ не перепроверяем
    env.run([])                                     # напрямую: больше не продаётся — сразу «снят»
    assert "Снят с продажи" in env.sent[-1]
