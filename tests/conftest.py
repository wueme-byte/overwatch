import time
from decimal import Decimal
import pytest
import giftnames
import justnow
import sales_past
from config.settings import settings
from kept import Kept
from models import NFTListing, Marketplace


@pytest.fixture(autouse=True)
def shared_secret(monkeypatch):
    """Лоты и цены для Autobuy подписаны (strike/prices.py)."""
    monkeypatch.setattr(settings, "VAULT_SECRET", "s3")


@pytest.fixture
def make_listing():
    def _make(**kw):
        d = dict(uid="getgems:a1", name="Myth Mask #1", collection_name="Myth Masks",
                 collection_address="EQcol", nft_address="a1", price_nano=5_000_000_000,
                 price_ton=Decimal("5"), price_usd=None, marketplace=Marketplace.GETGEMS,
                 listing_url="https://getgems.io/nft/a1", image_url=None, fetched_at=time.time())
        d.update(kw)
        return NFTListing(**d)
    return _make


@pytest.fixture(autouse=True)
def gift_names(monkeypatch):
    """Список подарков (api.changes.tg) — без сети."""
    names = ("Myth Mask", "Plush Pepe", "Loot Bag", "Berry Box", "Jelly Bunny", "Jack-in-the-Box", "Fresh Socks", "Ginger Cookie")
    monkeypatch.setattr(giftnames, "_names", Kept(3600, {giftnames.norm(n): n for n in names}, time.time()))


@pytest.fixture(autouse=True)
def nothing_just_happened():
    """Память «что случилось только что» — своя у каждого теста."""
    justnow.reset()


@pytest.fixture(autouse=True)
def no_past_sales(monkeypatch):
    """Прошлые продажи с маркетов — без сети (в .env на компьютере настоящие ключи)."""
    monkeypatch.setattr(sales_past, "SOURCES", {})


class FakeRedis:
    """Минимальная подмена Redis для тестов: get/setex/exists/pipeline."""
    def __init__(self):
        self.data = {}

    async def get(self, k):
        return self.data.get(k)

    async def setex(self, k, ttl, v):
        self.data[k] = v

    async def mget(self, keys):
        return [self.data.get(k) for k in keys]

    async def exists(self, *keys):
        return sum(k in self.data for k in keys)

    async def delete(self, k):
        return int(self.data.pop(k, None) is not None)

    async def hset(self, k, mapping):
        self.data.setdefault(k, {}).update(mapping)

    async def hgetall(self, k):
        return dict(self.data.get(k) or {})

    async def expire(self, k, ttl):
        return int(k in self.data)

    def pipeline(self):
        r, ops = self, []

        class P:
            def __getattr__(self, name):
                return lambda *a: ops.append((name, a)) or self

            async def execute(self):
                return [await getattr(r, n)(*a) for n, a in ops]
        return P()


@pytest.fixture
def fake_redis():
    return FakeRedis()


@pytest.fixture(autouse=True)
def no_first_page(monkeypatch):
    """В тестах первую страницу GetGems (firstpage.py) не качаем из сети.
    Тесты первой страницы подменяют live.first_page сами."""
    import live

    async def _none(redis, col_addr):
        return None
    monkeypatch.setattr(live, "first_page", _none)


@pytest.fixture(autouse=True)
def own_sales_db(tmp_path, monkeypatch):
    """У каждого теста своя пустая история продаж."""
    import sales
    monkeypatch.setattr(sales, "DB_PATH", str(tmp_path / "sales.db"))


@pytest.fixture(autouse=True)
def no_portals_key(monkeypatch):
    """Без ключа Portals — как до него (лоты Portals только зеркалом GetGems). Тесты Portals ставят его сами."""
    monkeypatch.delenv("PORTALS_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def no_real_http(monkeypatch):
    """Тесты в сеть не ходят: вместо общей HTTP-сессии (net.py) — пустышка,
    чтобы не открывать настоящую сессию и не оставлять её незакрытой."""
    import net
    monkeypatch.setattr(net, "session", lambda: object())


@pytest.fixture(autouse=True)
def no_chat_pause(monkeypatch):
    """Пауза между сообщениями одному человеку (alert_send.CHAT_GAP) в тестах не нужна — тест паузы включает её сам."""
    import alert_send
    monkeypatch.setattr(alert_send, "CHAT_GAP", 0.0)
