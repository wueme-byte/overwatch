"""Фирменная карточка уведомления (alertcard.py) и отправка ею (watcher._send), 13.12.2026."""
import asyncio
import io
from decimal import Decimal

from PIL import Image

import alertcard
import watcher
from models import Marketplace
from tests.test_watches import W, lot
from watch_match import LotIndex


def _img(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    assert im.format == "JPEG" and im.size == (alertcard.S, alertcard.S)
    return im


def _lot(image=None, **kw):
    d = dict(collection="Myth Masks", number="#115884", model="No Face Hunter", sub="Green · Nordic Wolf",
             price="12.95", market="Portals", image=image)
    d.update(kw)
    return alertcard.Lot(**d)


def test_every_tool_renders_with_and_without_picture():
    gift = Image.new("RGB", (500, 500), (90, 140, 90))
    for tool in alertcard.TOOLS:
        _img(alertcard.render_lot(alertcard.Card(tool, "−19.0%", "от флора модели 29.5 TON", [_lot(gift)])))
    _img(alertcard.render_lot(alertcard.Card("sniper", "NEW", "", [_lot(None)])))      # картинки нет


def test_long_words_do_not_break_the_card():
    long = _lot(None, collection="Extremely Long Collection Name", model="A Very Very Long Model Name Indeed",
                sub="Some Backdrop · Some Symbol With Long Name", price="1234567.89")
    _img(alertcard.render_lot(alertcard.Card("arb", "+11.6%", "продажа на Portals, после комиссий " * 4, [long])))


def test_summary_and_dip():
    lots = [_lot(None, number=f"#{i}", price=str(10 + i)) for i in range(4)]
    _img(alertcard.render_summary(alertcard.Card("sniper", "", "", lots, total=9)))
    _img(alertcard.render_dip(alertcard.Card("dip", "−9.8%", "флор за 1 час", [_lot(None)]),
                              "9050", "8159", [9050, 9000, 8800, 8400, 8159]))


def _capture(monkeypatch, photo_reply=None):
    sent = {"photo": [], "bot": []}

    async def bot_photo(payload, image):
        sent["photo"].append((payload, image))
        return photo_reply or {"ok": True}

    async def bot(method, payload):
        sent["bot"].append((method, payload))
        return {"ok": True}

    async def no_image(url):
        return None
    monkeypatch.setattr(watcher, "_bot_photo", bot_photo)
    monkeypatch.setattr(watcher, "_bot", bot)
    monkeypatch.setattr(alertcard, "gift_image", no_image)
    return sent


def test_send_uses_the_card(make_listing, monkeypatch):
    sent = _capture(monkeypatch)
    a = lot(make_listing, "a", "9.0")
    idx = LotIndex([a, lot(make_listing, "b", "10"), lot(make_listing, "c", "11")])
    w = {**W(mode="price", price=12.0, tool="model"), "lang": "ru"}
    assert asyncio.run(watcher._send(w, [a], idx=idx))
    payload, image = sent["photo"][0]
    _img(image)
    assert payload["caption"].startswith('📐 <b>UNDER MODEL · <tg-emoji emoji-id="')     # живое эмодзи Myth Masks
    assert "🎁</tg-emoji> Myth Masks</b>" in payload["caption"]
    buy, stop = payload["reply_markup"]["inline_keyboard"][0][0], payload["reply_markup"]["inline_keyboard"][1][1]
    assert buy["style"] == "success" and stop["style"] == "danger"
    assert not sent["bot"]


def test_card_failure_falls_back_to_the_old_message(make_listing, monkeypatch):
    sent = _capture(monkeypatch)

    def boom(card):
        raise RuntimeError("no fonts")
    monkeypatch.setattr(alertcard, "render_lot", boom)
    a = lot(make_listing, "a", "9.0")
    assert asyncio.run(watcher._send({**W(), "lang": "en"}, [a]))
    assert not sent["photo"] and sent["bot"][0][0] in ("sendPhoto", "sendMessage")


def test_rejected_card_is_resent_the_old_way(make_listing, monkeypatch):
    sent = _capture(monkeypatch, photo_reply={"ok": False, "error_code": 400, "description": "bad photo"})
    a = lot(make_listing, "a", "9.0")
    assert asyncio.run(watcher._send({**W(), "lang": "en"}, [a]))
    assert len(sent["photo"]) == 1 and len(sent["bot"]) == 1


def test_headlines_per_tool(make_listing):
    a = lot(make_listing, "a", "9.0")
    b = lot(make_listing, "b", "10", market=Marketplace.MRKT)
    idx = LotIndex([a, b, lot(make_listing, "c", "11")])
    ru = lambda **kw: {**W(**kw), "lang": "ru"}
    assert watcher._headline(ru(mode="cheaper", price=10.0), a, {}) == ("−10.0%", "дешевле 10 TON")
    assert watcher._headline(ru(tool="model"), a, {"vs_model": (Decimal("-19"), Decimal("29.5"))}) \
        == ("−19.0%", "от флора модели 29.5 TON")
    assert watcher._headline(ru(tool="arb"), a, {"arb": ("Portals", Decimal("12"), Decimal("11.6"))}) \
        == ("+11.6%", "продажа на Portals, после комиссий")
    assert watcher._headline(ru(tool="numbers", params={"max_price": 200}), a, {})[1] == "ваш максимум 200 TON"
    assert watcher._headline(ru(), a, {}) == ("NEW", "новый лот")


def test_gift_image_reads_all_chunks(monkeypatch):
    """Картинка приходит кусками — собрать целиком (13.12: брали только первый кусок)."""
    import net
    buf = io.BytesIO()
    Image.new("RGB", (500, 500), (200, 30, 30)).save(buf, "PNG")
    data = buf.getvalue()

    class Content:
        async def iter_chunked(self, n):
            for i in range(0, len(data), 1000):        # маленькими кусками
                yield data[i:i + 1000]

    class Resp:
        status, content = 200, Content()
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

    class Session:
        def get(self, url, **kw): return Resp()
    monkeypatch.setattr(net, "session", lambda: Session())
    img = asyncio.run(alertcard.gift_image("https://i.getgems.io/x.png"))
    assert img is not None and img.size == (500, 500)
    assert asyncio.run(alertcard.gift_image("http://insecure/x.png")) is None


def test_collection_emoji_in_caption(make_listing):
    """Живое эмодзи коллекции (custom emoji) — в шапке подписи; нет эмодзи — без него."""
    assert alertcard.collection_emoji("Scared Cats").startswith('<tg-emoji emoji-id="')
    assert alertcard.collection_emoji("Resistance Dogs") == ""          # в наборе такого подарка нет
    assert alertcard.collection_emoji("Nope") == ""
    a = lot(make_listing, "a", "9.0")
    cap = watcher._caption({**W(collection="Scared Cats"), "lang": "en"}, [a])
    assert cap.startswith('🎯 <b>SNIPER · <tg-emoji emoji-id="') and "🎁</tg-emoji> Scared Cats</b>" in cap
    assert len(alertcard.COLLECTION_EMOJI) == 117


def test_model_emoji_before_the_model(make_listing, monkeypatch):
    monkeypatch.setattr(alertcard, "MODEL_EMOJI", {"Myth Masks": {"Pink Crush": "555"}})
    a = lot(make_listing, "a", "9.0")                          # модель Pink Crush, фон Black
    cap = watcher._caption({**W(), "lang": "en"}, [a])
    assert '<tg-emoji emoji-id="555">🎁</tg-emoji> <b>Pink Crush</b> · Black\nMyth Mask #a' in cap
    assert "💰 <b>9 TON</b> · Portals" in cap and "<blockquote>" in cap
    many = watcher._caption({**W(), "lang": "en"}, [a, lot(make_listing, "b", "9.5", model="Other")])
    assert '<blockquote><tg-emoji emoji-id="555">🎁</tg-emoji> Pink Crush — ' in many and "\nOther — " in many
    assert alertcard.model_emoji("Myth Masks", None) == ""



def test_first_check_sends_nothing(make_listing, monkeypatch):
    """13.12 (решение владельца): при включении слежка не шлёт «что продаётся сейчас» — только запоминает."""
    async def tg(w, addr):
        return []
    monkeypatch.setattr(watcher, "_telegram", tg)
    monkeypatch.setattr(watcher.watches, "lots_of", lambda wid: {})
    lots = [lot(make_listing, str(i), str(10 + i)) for i in range(30)]
    w = {**W(mode="price", price=100.0), "checked_at": None}
    plan = asyncio.run(watcher._plan(w, LotIndex(lots), "EQcol", {}, 0))
    assert plan.ok == [] and len(plan.found) == 30 and plan.first


def test_rares_summary_explains_itself(make_listing):
    a = lot(make_listing, "1", "9", model="Stan Lee")
    b = lot(make_listing, "2", "9.5", model="Uncle Sam")
    idx = LotIndex([a, b, lot(make_listing, "3", "10", model="Common")],
                   {"Stan Lee": "0.6%", "Uncle Sam": "0.5%", "Common": "2%"})
    cap = watcher._caption({**W(tool="rares"), "lang": "ru"}, [a, b], idx=idx)
    assert "Новых лотов: 2" in cap
    assert "🔹 Самые редкие модели: Uncle Sam 0.5%, Stan Lee 0.6%" in cap
    assert "Stan Lee 0.6% · #1 — <b>9 TON</b>" in cap
    assert watcher._criterion({**W(tool="rares"), "lang": "ru"}, idx) == "самые редкие: Uncle Sam 0.5%, Stan Lee 0.6%"
    _img(alertcard.render_summary(alertcard.Card("rares", "", "самые редкие: Uncle Sam 0.5%", [
        _lot(None, note="Stan Lee · 0.6%"), _lot(None, note="Uncle Sam · 0.5%")], total=59,
        title="Сейчас в продаже · 59")))


def test_same_card_is_drawn_once_and_resent_by_file_id(make_listing, monkeypatch):
    """Шаг 6: одинаковую карточку (тот же лот и цифры) рисуем и загружаем один раз, дальше — по file_id."""
    renders, uploads, by_id = [], [], []
    monkeypatch.setattr(watcher, "_card_ids", watcher.OrderedDict())

    async def no_image(url):
        return None
    real_render = alertcard.render_lot

    def render(card):
        renders.append(1)
        return real_render(card)

    async def bot_photo(payload, image):
        uploads.append(payload["chat_id"])
        return {"ok": True, "result": {"photo": [{"file_id": "small"}, {"file_id": "BIG"}]}}

    async def bot(method, payload):
        by_id.append((payload["chat_id"], payload["photo"]))
        return {"ok": True}
    monkeypatch.setattr(alertcard, "gift_image", no_image)
    monkeypatch.setattr(alertcard, "render_lot", render)
    monkeypatch.setattr(watcher, "_bot_photo", bot_photo)
    monkeypatch.setattr(watcher, "_bot", bot)

    async def no_wait(chat_id):
        return None
    monkeypatch.setattr(watcher, "_pace", no_wait)
    a = lot(make_listing, "a", "9.0")
    for uid in (1, 2, 3):
        assert asyncio.run(watcher._send({**W(user_id=uid, tool="model"), "lang": "ru"}, [a]))
    assert len(renders) == 1 and uploads == [1]
    assert by_id == [(2, "BIG"), (3, "BIG")]
    # другой язык карточки — другая картинка
    assert asyncio.run(watcher._send({**W(user_id=4, tool="model"), "lang": "en"}, [a]))
    assert len(renders) == 2


def test_one_chat_gets_at_most_one_message_per_second(monkeypatch):
    slept = []

    async def fake_sleep(s):
        slept.append(s)
    monkeypatch.setattr(watcher.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(watcher, "_chat_last", {})
    monkeypatch.setattr(watcher, "CHAT_GAP", 1.0)

    async def main():
        await watcher._pace(7)          # первому — сразу
        await watcher._pace(8)          # другому человеку — тоже сразу
        await watcher._pace(7)          # тому же — подождать до секунды
    asyncio.run(main())
    assert len(slept) == 1 and 0 < slept[0] <= watcher.CHAT_GAP
