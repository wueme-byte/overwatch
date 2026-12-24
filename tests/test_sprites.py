"""Общая картинка моделей (sprites.py)."""
import asyncio
import io
import json

from PIL import Image

import sprites


def _png(color, size=(200, 160)):
    out = io.BytesIO()
    Image.new("RGBA", size, color).save(out, "PNG")
    return out.getvalue()


def test_compose_grid_and_missing():
    icons = [_png((255, 0, 0, 255)), None, b"not an image"] + [_png((0, 0, 255, 255))] * 10
    data, missing = sprites.compose(icons)
    assert missing == [1, 2]
    im = Image.open(io.BytesIO(data))
    assert im.format == "WEBP"
    assert im.size == (sprites.COLS * sprites.TILE, 2 * sprites.TILE)   # 13 иконок → 2 ряда
    # картинка вписана в клетку по центру: в середине первой клетки — красный
    r, _g, b, a = im.convert("RGBA").getpixel((sprites.TILE // 2, sprites.TILE // 2))
    assert r > 200 and b < 60 and a > 200


def test_version_depends_on_models_only():
    a = sprites._version(["A", "B"])
    assert a == sprites._version(["A", "B"]) and a != sprites._version(["A", "B", "C"])


def test_file_path_rejects_foreign_names(tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "DIR", tmp_path)
    (tmp_path / "myth-masks-0123456789ab.webp").write_bytes(b"x")
    assert sprites.file_path("myth-masks-0123456789ab.webp") is not None
    for bad in ["../etc/passwd", "myth-masks-0123456789ab.json", "x.webp", "myth-masks-0123456789ab.webp/.."]:
        assert sprites.file_path(bad) is None


def test_build_then_ready_and_old_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "DIR", tmp_path)

    async def fake_fetch(address, gift, models):
        return [_png((0, 255, 0, 255)) for _ in models]
    monkeypatch.setattr(sprites, "_fetch_icons", fake_fetch)
    # старая картинка этой коллекции и чужая с похожим началом имени
    (tmp_path / "pet-snakes-aaaaaaaaaaaa.webp").write_bytes(b"old")
    (tmp_path / "pet-snakes-aaaaaaaaaaaa.json").write_text("{}")
    (tmp_path / "pet-snakes-2-bbbbbbbbbbbb.webp").write_bytes(b"other")

    async def run():
        first = await sprites.sprite_info("Pet Snakes", "EQ", "Pet Snake", ["B", "A"])
        assert first == {"ready": False}
        while sprites._building:
            await asyncio.sleep(0.01)
        return await sprites.sprite_info("Pet Snakes", "EQ", "Pet Snake", ["A", "B"])
    info = asyncio.run(run())
    assert info["ready"] and info["models"] == {"A": 0, "B": 1} and info["missing"] == []
    name = info["url"].rsplit("/", 1)[1]
    assert sprites.file_path(name) is not None
    assert not (tmp_path / "pet-snakes-aaaaaaaaaaaa.webp").exists()      # старая убрана
    assert (tmp_path / "pet-snakes-2-bbbbbbbbbbbb.webp").exists()         # чужая не тронута
    assert json.loads((tmp_path / name.replace(".webp", ".json")).read_text())["tile"] == sprites.TILE


def test_prebuild_all_builds_missing_and_skips_ready(tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "DIR", tmp_path)
    monkeypatch.setattr(sprites, "LOOP_PAUSE", 0)
    built = []

    async def fake_fetch(address, gift, models):
        built.append(gift)
        return [_png((0, 0, 255, 255)) for _ in models]

    async def fake_names(session):
        return {}

    async def fake_resolve(session, by_norm, name, address):
        return name[:-1]          # "Pet Snakes" → "Pet Snake"

    class FakeRedis:
        data = {"nft:rarity:Pet Snakes": {"A": "1%", "B": "2%", "__changes": "1"},
                "nft:rarity:Pool Floats": {"X": "3%", "__changes": "1"},
                "nft:rarity:Empty Ones": {"__changes": "1"}}

        async def hgetall(self, key):
            return dict(self.data.get(key, {}))
    monkeypatch.setattr(sprites, "_fetch_icons", fake_fetch)
    monkeypatch.setattr(sprites.giftnames, "fetch_gift_names", fake_names)
    monkeypatch.setattr(sprites.giftnames, "resolve", fake_resolve)
    cols = [{"name": "Pet Snakes", "address": "EQ1"}, {"name": "Pool Floats", "address": "EQ2"},
            {"name": "Empty Ones", "address": "EQ3"}]
    assert asyncio.run(sprites.prebuild_all(FakeRedis(), cols)) == 2
    assert built == ["Pet Snake", "Pool Float"]
    # второй проход: всё уже готово — ничего не качает
    assert asyncio.run(sprites.prebuild_all(FakeRedis(), cols)) == 0
    assert built == ["Pet Snake", "Pool Float"]


def test_model_image_downloads_once_and_shrinks(tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "DIR", tmp_path)
    calls = []

    async def fake_download(session, url):
        calls.append(url)
        return _png((255, 0, 0, 255), size=(800, 600))
    monkeypatch.setattr(sprites, "_download", fake_download)

    async def run():
        a, b = await asyncio.gather(sprites.model_image("Myth Masks", "EQ", "Myth Mask", "Dark Knight"),
                                    sprites.model_image("Myth Masks", "EQ", "Myth Mask", "Dark Knight"))
        c = await sprites.model_image("Myth Masks", "EQ", "Myth Mask", "Dark Knight")
        return a, b, c
    a, b, c = asyncio.run(run())
    assert a == b == c and a.is_file()
    assert len(calls) == 1                                   # одна загрузка на всех
    im = Image.open(a)
    assert im.format == "WEBP" and max(im.size) == sprites.LARGE


def test_covers_built_once_and_renamed_on_change(tmp_path, monkeypatch):
    """Лёгкие картинки коллекций: собираются один раз; сменился источник — новое имя, старый файл живёт."""
    monkeypatch.setattr(sprites, "DIR", tmp_path)
    monkeypatch.setattr(sprites, "_covers", None)
    monkeypatch.setattr(sprites, "COVER_PAUSE", 0)
    calls = []

    async def fake_download(session, url):
        calls.append(url)
        return None if "broken" in url else _png("red" if "old" in url else "blue", (352, 352))
    monkeypatch.setattr(sprites, "_download", fake_download)
    monkeypatch.setattr(sprites.net, "session", lambda: None)
    cols = [{"name": "Myth Masks", "image": "https://x/old"}, {"name": "Bad", "image": "https://x/broken"}, {"name": "No"}]
    assert sprites.cover_url("Myth Masks") is None
    assert asyncio.run(sprites.build_covers(cols)) == 1
    first = sprites.cover_url("Myth Masks")
    path = sprites.cover_path(first.rsplit("/", 1)[1])
    with Image.open(path) as im:
        assert im.size == (sprites.COVER, sprites.COVER) and im.format == "WEBP"
    assert sprites.cover_url("Bad") is None and sprites.cover_path("../index.json") is None
    calls.clear()
    assert asyncio.run(sprites.build_covers(cols[:1])) == 0 and calls == []          # второй раз не качаем
    cols[0]["image"] = "https://x/new"
    assert asyncio.run(sprites.build_covers(cols[:1])) == 1
    assert sprites.cover_url("Myth Masks") != first and path.is_file()
