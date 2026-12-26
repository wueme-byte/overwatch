"""Приветствие бота: гифка загружается один раз, а если Telegram её не принял — человек всё равно получает текст."""
import asyncio
from types import SimpleNamespace as NS
import pytest
from telegram.error import BadRequest
from bot import handlers


class Message:
    def __init__(self, broken=False):
        self.broken, self.gifs, self.texts = broken, [], []

    async def reply_animation(self, animation, **k):
        if self.broken:
            raise BadRequest("wrong file")
        self.gifs.append((animation, k["caption"]))
        return NS(animation=NS(file_id="G1"))

    async def reply_text(self, text, **k):
        self.texts.append(text)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(handlers, "_gif_id", "")


def test_gif_is_uploaded_once():
    m = Message()
    for _ in range(2):
        asyncio.run(handlers._hello(m, None))
    assert [g for g, _ in m.gifs] == [handlers.HELLO_GIF, "G1"] and not m.texts
    assert handlers.HELLO_GIF.is_file()


def test_text_when_gif_fails():
    m = Message(broken=True)
    asyncio.run(handlers._hello(m, None))
    assert len(m.texts) == 1 and "Overwatch" in m.texts[0] and "tg-emoji" not in m.texts[0]


def test_caption_fits_telegram():
    import re
    assert len(re.sub(r"<[^>]+>", "", handlers.HELLO.format(logo=handlers.LOGO)).encode("utf-16-le")) // 2 <= 1024
