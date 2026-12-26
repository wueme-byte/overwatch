"""Фирменная карточка уведомления слежки — стиль B (выбор пользователя 13.12.2026).

Вместо голого фото лота бот присылает картинку 1080×1080 в стиле Overwatch и в цвете
инструмента: чип инструмента, подарок, крупная цена, маркет и плашка с главной цифрой
(«−19.0% к флору модели», «+11.6% после комиссий»). В Telegram у текста цвет не задать —
цвет инструмента живёт только здесь, в картинке.

Три вида:
  * render_lot     — один лот (все инструменты, кроме Floor drop);
  * render_summary — несколько лотов разом: сетка до 4 подарков, остальное — «+N»;
  * render_dip     — Floor drop: было → стало, линия флора за окно, самый дешёвый лот.

Слова на карточке — только для языков, которые знает шрифт (CARD_LANGS: латиница и кириллица).
Для остальных (zh, ar, fa) на карточке только цифры и названия, а пояснение идёт в подпись
(watcher._caption). Шрифты — в assets/fonts (OFL, лицензии рядом).

Рисование — синхронное (Pillow, ~0.1 с): вызывать через asyncio.to_thread. Картинки подарков
качает gift_image (CDN маркета, не API GetGems — лимит не тратит).
"""
import io
import json
import logging
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlparse

import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import giftart
import net
import parsehealth

log = logging.getLogger("AlertCard")

FONTS = Path(__file__).parent / "assets" / "fonts"
S = 1080                      # сторона карточки, px
M = 54                        # поля
CUR = "GRAM"          # монета в сообщениях и на карточках (13.12.2026, владелец: везде GRAM вместо TON)
CUR_LOGO = Path(__file__).parent / "assets" / "gram.png"   # логотип монеты рядом с «GRAM» (нет файла — только слово)
_cur_logo: dict[int, Image.Image | None] = {}
CARD_LANGS = {"en", "ru", "tr"}
GIFT_TIMEOUT = 6              # с — ждать картинку подарка
FRAG_TIMEOUT = 3              # с — сам подарок с Fragment через прокси (обычно 1.2–2.5 с); дольше — картинка модели
GIFT_MAX_BYTES = 3_000_000
ALT = "alt:"                  # «своей картинки у лота нет — найти» (alt_ref: «alt:<подарок>|<модель>|<фон>|<символ>»)
MODEL_PNG = "https://cdn.changes.tg/gifts/models/{gift}/png/{model}.png"   # модель 1024 px, фон прозрачный
_tme_urls: OrderedDict[str, str | None] = OrderedDict()   # имя подарка → og:image со страницы t.me
TME_URLS_MAX = 2000

# id → (имя на карточке, цвет, значок в подписи). Цвета — как у плиток в приложении
# (frontend/src/pages/equipment/tools.js), чтобы инструмент узнавался и там, и тут.
TOOLS = {
    "sniper":  ("SEARCH ALERT", "#34e07a", "🎯"),
    "model":   ("UNDER MODEL", "#38bdf8", "📐"),
    "arb":     ("ARBITRAGE", "#facc15", "⚖️"),
    "rares":   ("RARES", "#e879f9", "✨"),   # 13.12: 💎 теперь у цены
    "black":   ("BLACK HUNTER", "#e8efe9", "🖤"),
    "dip":     ("FLOOR DROP", "#f87171", "📉"),
    "numbers": ("NUMBERS", "#fb923c", "🔢"),
    "target":  ("TARGET", "#ff4d5e", "🔴"),   # 14.12: один подарок (🎯 уже у Sniper)
}


def tool_of(tool_id: str | None) -> tuple[str, str, str]:
    return TOOLS.get(tool_id or "sniper", TOOLS["sniper"])


# Живые эмодзи (custom emoji). Ботам их можно, пока у владельца бота Telegram Premium (Bot API 9.4);
# без него Telegram покажет запасной символ 🎁.
#   collection_emoji.json — коллекция → эмодзи подарка (набор t.me/addemoji/gifts_soon; сопоставлено
#                           13.12.2026 по обложкам и проверено владельцем; у 8 коллекций эмодзи нет);
#   model_emoji.json      — коллекция → {модель → эмодзи} (наборы <подарок>_by_TgEmojiBot, по одному
#                           на подарок; сопоставлено 13.12.2026 по картинкам моделей из спрайтов).
def _load(name: str) -> dict:
    try:
        return json.loads((Path(__file__).parent / "assets" / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning(f"{name} не прочитан: {e!r}")
        return {}


COLLECTION_EMOJI: dict[str, str] = _load("collection_emoji.json")
MODEL_EMOJI: dict[str, dict[str, str]] = _load("model_emoji.json")


def _tg_emoji(eid: str | None) -> str:
    return f'<tg-emoji emoji-id="{eid}">🎁</tg-emoji> ' if eid else ""


def model_emoji(collection: str, model: str | None) -> str:
    """HTML живого эмодзи модели с пробелом после — или пусто."""
    return _tg_emoji((MODEL_EMOJI.get(collection) or {}).get(model or ""))


def collection_emoji(name: str) -> str:
    """HTML живого эмодзи коллекции с пробелом после — или пусто, если его нет."""
    return _tg_emoji(COLLECTION_EMOJI.get(name))


@dataclass
class Lot:
    """Что карточке нужно знать о лоте."""
    collection: str
    number: str               # «#115884»
    model: str
    sub: str                  # «Green · Nordic Wolf»
    price: str                # «12.95»
    market: str               # «Portals»
    image: Image.Image | None = None
    note: str = ""            # сводка: строка под ценой — модель и её редкость («Stan Lee · 0.6%»)


@dataclass
class Card:
    tool: str                 # id инструмента
    big: str                  # главная цифра: «−4.1%», «#777»
    what: str = ""            # пояснение к ней (пусто — языка нет в шрифте)
    lots: list[Lot] = field(default_factory=list)
    more: str = ""            # вторая строка плашки: «средняя цена продаж 48 GRAM · за неделю: 3»
    total: int = 0            # сводка: сколько лотов всего (на карточке — до 4)
    title: str = ""           # сводка: заголовок («Сейчас в продаже · 59»); пусто — «×59»


# ── шрифты и мелочи ─────────────────────────────────────────────────────

_font_cache: dict = {}


def _font(name: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    key = (name, size, weight)
    if key not in _font_cache:
        f = ImageFont.truetype(str(FONTS / name), size)
        if weight:
            f.set_variation_by_axes([weight])
        _font_cache[key] = f
    return _font_cache[key]


def chakra(size): return _font("ChakraPetch-Bold.ttf", size)
def manrope(size, w=700): return _font("Manrope[wght].ttf", size, w)
def mono(size, w=700): return _font("JetBrainsMono[wght].ttf", size, w)


def _rgb(h: str) -> tuple[int, int, int]:
    n = int(h.lstrip("#"), 16)
    return n >> 16, (n >> 8) & 255, n & 255


def _spaced(d: ImageDraw.ImageDraw, xy, text: str, font, fill, spacing: int) -> float:
    """Текст с разрядкой; возвращает x конца."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing
    return x


def _spaced_len(d, text: str, font, spacing: int) -> float:
    return sum(d.textlength(ch, font=font) + spacing for ch in text) - spacing


def _cut(x0, y0, x1, y1, c):
    """Многоугольник с двумя срезанными углами — как плашки в приложении."""
    return [(x0 + c, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1), (x0, y1), (x0, y0 + c)]


def _wrap(d, text: str, font, width: float, max_lines: int = 3) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:                      # не влезло — режем с многоточием
        lines = lines[:max_lines]
        while lines[-1] and d.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def _fit(d, text: str, sizes: tuple[int, ...], width: float, font=chakra):
    """Самый крупный размер шрифта, при котором текст влезает в ширину."""
    for s in sizes:
        f = font(s)
        if d.textlength(text, font=f) <= width:
            return f
    return font(sizes[-1])


# ── основа: фон, чип, подпись бренда ────────────────────────────────────

# Эмблема инструмента водяным знаком на фоне (15.12.2026, просьба владельца): та же сценка, что в
# Equipment (assets/tool_emblems/<id>.png — нарисованы из Equipment/Emblem.jsx), крупно, с наклоном,
# приглушённым неоном — карточка узнаётся по инструменту, а текст читается как раньше. Только на
# карточке одного лота (render_lot): на сводке её рвут плитки, на Floor drop она спорит с графиком.
WM = {"size": 200, "angle": -10, "center": (155, 560),          # слева, в свободном месте под моделью (15.12: в 3 раза меньше)
      "glow": ((10, 0.30), (4, 0.34), (1, 0.36)),                # неон: слои света (размытие, сила)
      "core": 0.26, "white": 0.35}                                # сердцевина линий, светлее к белому;
# ярче — неон перебивает цену и строку фона (проверено 15.12 на четырёх инструментах)
_emblems: dict[str, Image.Image | None] = {}


def _emblem(tool: str) -> Image.Image | None:
    if tool not in _emblems:
        try:
            _emblems[tool] = Image.open(Path(__file__).parent / "assets" / "tool_emblems" / f"{tool}.png").convert("RGBA")
        except OSError:
            _emblems[tool] = None
    return _emblems[tool]


def _watermark(img: Image.Image, tool: str) -> None:
    """Эмблема неоном: несколько слоёв размытого света цветом инструмента и светлая тонкая сердцевина."""
    em = _emblem(tool)
    if em is None:
        return
    em = em.resize((WM["size"], WM["size"]), Image.LANCZOS).rotate(WM["angle"], resample=Image.BICUBIC, expand=True)
    x, y = WM["center"][0] - em.width // 2, WM["center"][1] - em.height // 2
    alpha = em.getchannel("A")
    for blur, k in WM["glow"]:
        layer = em.copy()
        layer.putalpha(alpha.filter(ImageFilter.GaussianBlur(blur)).point(lambda v, k=k: min(255, int(v * k))))
        img.paste(layer, (x, y), layer)
    if WM["core"]:
        core = Image.blend(em, Image.new("RGBA", em.size, (255, 255, 255, 255)), WM["white"])
        core.putalpha(alpha.point(lambda v: int(v * WM["core"])))
        img.paste(core, (x, y), core)


def _base(tool: str, watermark: bool = False) -> tuple[Image.Image, ImageDraw.ImageDraw, tuple[int, int, int]]:
    name, hexcolor, _ = tool_of(tool)
    color = _rgb(hexcolor)
    img = Image.new("RGB", (S, S), (11, 11, 16))
    # пятно цвета инструмента справа сверху
    glow = Image.radial_gradient("L").resize((S * 2, S * 2))
    glow = glow.crop((S // 2 - 300, S // 2 + 160, S // 2 - 300 + S, S // 2 + 160 + S))
    glow = glow.point(lambda v: int((255 - v) * 0.30))
    img.paste(Image.new("RGB", (S, S), color), (0, 0), glow)
    if watermark:
        _watermark(img, tool or "sniper")            # под сеткой и текстом
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(24, S, 48):                       # точечная сетка, как на главной
        for x in range(24, S, 48):
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 255, 255, 14))
    f = chakra(40)
    tw = _spaced_len(d, name, f, 6)
    d.polygon(_cut(M, M, M + 98 + tw, 128, 18), fill=(*color, 30), outline=(*color, 130))
    d.ellipse((M + 26, 82, M + 50, 106), fill=color)
    _spaced(d, (M + 68, 68), name, f, color, 6)
    fm = mono(30)
    _spaced(d, (S - M - _spaced_len(d, "OVERWATCH", fm, 5), 78), "OVERWATCH", fm, (255, 255, 255, 100), 5)
    return img, d, color


def _gift(img, d, gift: Image.Image | None, x, y, size, color, radius=40):
    """Подарок в скруглённой рамке; нет картинки — пустая рамка цвета инструмента."""
    d.rounded_rectangle((x - 4, y + 24, x + size + 4, y + size + 34), radius + 4, fill=(0, 0, 0, 110))
    if gift is not None:
        g = gift.convert("RGB").resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius, fill=255)
        img.paste(g, (x, y), mask)
    else:
        d.rounded_rectangle((x, y, x + size, y + size), radius, fill=(*color, 24))
    d.rounded_rectangle((x - 2, y - 2, x + size + 2, y + size + 2), radius + 2, outline=(*color, 140), width=3)


def _logo(h: int) -> Image.Image | None:
    """Логотип монеты высотой h (кэш по размеру); файла нет — None."""
    if h not in _cur_logo:
        try:
            src = Image.open(CUR_LOGO).convert("RGBA")
            _cur_logo[h] = src.resize((round(src.width * h / src.height), h), Image.LANCZOS)
        except (OSError, ValueError):
            _cur_logo[h] = None
    return _cur_logo[h]


def _currency(img, d, x: float, y: float, size: int, fill) -> None:
    """Логотип монеты и «GRAM» (13.12.2026: логотип рядом со словом — просьба владельца)."""
    f = chakra(size)
    logo = _logo(round(size * 0.9))
    if logo is not None:
        top = round(y + (f.getbbox(CUR)[1] + f.getbbox(CUR)[3]) / 2 - logo.height / 2)
        img.paste(logo, (round(x), top), logo)
        x += logo.width + size * 0.2
    d.text((x, y), CUR, font=f, fill=fill)


def _price_row(img, d, price: str, market: str, y: int):
    fp = _fit(d, price, (150, 130, 110, 96), S - 2 * M - 360)
    d.text((M, y), price, font=fp, fill=(255, 255, 255))
    px = M + d.textlength(price, font=fp) + 24
    _currency(img, d, px, y + fp.size - 70, 54, (255, 255, 255, 140))
    mk = market.upper()
    fm = mono(34)
    _spaced(d, (S - M - _spaced_len(d, mk, fm, 6), y + fp.size - 52), mk, fm, (255, 255, 255, 160), 6)


MORE_H = 68                   # высота второй строки плашки, px


def _badge(d, card: Card, color):
    """Плашка снизу: главная цифра цветом инструмента и пояснение."""
    fb, fw = chakra(58), manrope(38, 650)
    bw = d.textlength(card.big, font=fb)
    lines = _wrap(d, card.what, fw, S - 2 * M - bw - 80, max_lines=2) if card.what else []
    bh = max(96, (20 if card.more else 40) + 46 * len(lines))      # со второй строкой — плотнее, чтобы не задеть цену
    by = S - M - bh - (MORE_H if card.more else 0)
    d.rectangle((M, by, S - M, S - M), fill=(*color, 30), outline=(*color, 130), width=3)
    if card.more:                                    # 26.12: под причиной — за сколько такие продают на самом деле
        width = S - 2 * M - 60
        fm = _fit(d, card.more, (36, 32, 28), width, font=lambda size: manrope(size, 750))
        d.line((M + 30, by + bh, S - M - 30, by + bh), fill=(255, 255, 255, 45), width=2)
        d.text((M + 30, by + bh + (MORE_H - fm.size * 1.3) / 2), _wrap(d, card.more, fm, width, max_lines=1)[0], font=fm,
               fill=(255, 255, 255))
    d.text((M + 30, by + bh / 2 - 34), card.big, font=fb, fill=color)
    ty = by + bh / 2 - 23 * len(lines)
    for line in lines:
        d.text((M + 30 + bw + 30, ty), line, font=fw, fill=(255, 255, 255, 215))
        ty += 46


def _out(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92, optimize=True)     # Telegram всё равно пережмёт в JPEG
    return buf.getvalue()


def _left_column(d, lot: Lot, top: str, x0: int, width: int, y: int = 200) -> int:
    """Слева от подарка: коллекция, крупно номер (или «было → стало»), модель, фон."""
    d.text((x0, y), lot.collection, font=manrope(42, 700), fill=(255, 255, 255, 150))
    y += 58
    fn = _fit(d, top, (76, 64, 54, 46), width)
    for line in _wrap(d, top, fn, width, max_lines=2):
        d.text((x0, y), line, font=fn, fill=(255, 255, 255))
        y += fn.size + 8
    y += 16
    for line in _wrap(d, lot.model, manrope(40, 650), width, max_lines=2):
        d.text((x0, y), line, font=manrope(40, 650), fill=(255, 255, 255, 200))
        y += 50
    for line in _wrap(d, lot.sub, manrope(36, 550), width, max_lines=2):
        d.text((x0, y), line, font=manrope(36, 550), fill=(255, 255, 255, 130))
        y += 46
    return y


# ── три вида карточек ───────────────────────────────────────────────────

def render_lot(card: Card) -> bytes:
    lot = card.lots[0]
    img, d, color = _base(card.tool, watermark=True)
    gx, gy, gs = S - M - 500, 176, 500
    _gift(img, d, lot.image, gx, gy, gs, color)
    _left_column(d, lot, lot.number, M, gx - M - 30)
    _price_row(img, d, lot.price, lot.market, 664 if card.more else 720)
    _badge(d, card, color)
    return _out(img)


def render_summary(card: Card) -> bytes:
    """Несколько лотов: заголовок и правило инструмента, сетка 2×2 (номер и маркет — на картинке,
    под ней цена, модель и редкость), больше 4 — «+N» на последнем."""
    img, d, color = _base(card.tool)
    lots = card.lots[:4]
    total = card.total or len(card.lots)
    width = S - 2 * M
    d.text((M, 150), lots[0].collection, font=manrope(38, 700), fill=(255, 255, 255, 150))
    title = card.title or f"×{total}"
    ft = _fit(d, title, (52, 46, 40), width, font=lambda size: manrope(size, 800))
    d.text((M, 198), title, font=ft, fill=(255, 255, 255))
    if card.what:
        line = _wrap(d, card.what, manrope(30, 650), width, max_lines=1)[0]
        d.text((M, 262), line, font=manrope(30, 650), fill=color)
    tile, cols, rows = 236, (M, S // 2 + 10), (316, 682)
    for i, lot in enumerate(lots):
        x, y = cols[i % 2], rows[i // 2]
        _gift(img, d, lot.image, x, y, tile, color, radius=24)
        d.text((x + 14, y + 12), lot.number, font=mono(24), fill=(255, 255, 255, 235),
               stroke_width=3, stroke_fill=(0, 0, 0, 170))
        d.text((x + 14, y + tile - 40), lot.market.upper(), font=mono(22), fill=(255, 255, 255, 220),
               stroke_width=3, stroke_fill=(0, 0, 0, 170))
        fp = _fit(d, lot.price, (54, 48, 42), S // 2 - M - 100)
        d.text((x, y + tile + 10), lot.price, font=fp, fill=(255, 255, 255))
        _currency(img, d, x + d.textlength(lot.price, font=fp) + 10, y + tile + 10 + fp.size - 30, 26,
                  (255, 255, 255, 140))
        if lot.note:
            note = _wrap(d, lot.note, manrope(26, 650), S // 2 - M - 20, max_lines=1)[0]
            d.text((x, y + tile + 72), note, font=manrope(26, 650), fill=(255, 255, 255, 180))
    more = total - len(lots)
    if more > 0:
        x, y = cols[1], rows[1]
        d.rounded_rectangle((x + tile - 110, y + 12, x + tile - 12, y + 70), 20, fill=(0, 0, 0, 170))
        d.text((x + tile - 96, y + 16), f"+{more}", font=chakra(44), fill=color)
    return _out(img)


def render_dip(card: Card, was: str, now: str, points: list[float]) -> bytes:
    """Floor drop: было → стало крупно, линия флора за окно, справа — самый дешёвый лот."""
    lot = card.lots[0]
    img, d, color = _base(card.tool)
    gx, gy, gs = S - M - 420, 176, 420
    _gift(img, d, lot.image, gx, gy, gs, color)
    width = gx - M - 30
    y = _left_column(d, Lot(lot.collection, "", "", "", "", ""), f"{was} → {now}", M, width)
    # линия флора: от пика к сейчас, область под ней — цветом инструмента
    if len(points) >= 2:
        x0, x1, y0, y1 = M, M + width, max(y + 20, 470), 650
        lo, hi = min(points), max(points)
        span = (hi - lo) or 1
        pts = [(x0 + (x1 - x0) * i / (len(points) - 1), y1 - (p - lo) / span * (y1 - y0)) for i, p in enumerate(points)]
        d.polygon([*pts, (x1, y1), (x0, y1)], fill=(*color, 40))
        d.line(pts, fill=color, width=5, joint="curve")
        d.ellipse((pts[-1][0] - 10, pts[-1][1] - 10, pts[-1][0] + 10, pts[-1][1] + 10), fill=color)
    _price_row(img, d, lot.price, lot.market, 720)
    _badge(d, card, color)
    return _out(img)


# ── картинка подарка ────────────────────────────────────────────────────

def alt_ref(name: str | None, model: str | None, backdrop: str | None = None, symbol: str | None = None) -> str | None:
    """У лота своей картинки нет (маркет Telegram; 13.12.2026: у Floor drop была пустая рамка,
    Fragment серверу напрямую отвечает 403). Найдём (gift_image), 15.12.2026: подарок, собранный из
    модели, фона и символа (giftart.py, ~0.2 с); не вышло — настоящий подарок с Fragment через прокси;
    не вышло — картинка модели (cdn.changes.tg, без фона); не вышло — превью со страницы t.me/nft
    (160 px). Без номера — None."""
    if not (name and "#" in name):
        return None
    return f"{ALT}{name}|{model or ''}|{backdrop or ''}|{symbol or ''}"


# картинки этих сайтов нашему серверу не отдают (nft.fragment.com — 403; 15.12.2026: лоты Portals
# из Partner API часто дают именно её) — вместо них картинка модели или превью t.me (alt_ref)
NO_IMAGE_HOSTS = {"nft.fragment.com", "fragment.com"}


FRAG_GIFT = "https://nft.fragment.com/gift/{slug}.large.jpg"   # настоящий подарок 640 px: модель, фон, символ


def image_ref(url: str | None, name: str | None, model: str | None,
              backdrop: str | None = None, symbol: str | None = None) -> str | None:
    """Что рисовать на карточке: своя картинка лота, если сервер может её скачать (GetGems, MRKT —
    уже настоящий подарок с фоном и символом), иначе — alt_ref (gift_image найдёт подарок сам)."""
    host = (urlparse(url).hostname or "") if url else ""
    return url if url and host not in NO_IMAGE_HOSTS else alt_ref(name, model, backdrop, symbol)


def lot_image_ref(lot) -> str | None:
    """image_ref для лота (NFTListing): фон и символ — из его атрибутов."""
    a = lot.attributes or {}
    return image_ref(lot.image_url, lot.name, lot.model, a.get("Backdrop"), a.get("Symbol"))


async def _fragment_gift(name: str) -> Image.Image | None:
    """Настоящий подарок (модель на своём фоне с символами) — картинка Fragment. Нашему серверу
    Fragment отвечает 403, поэтому через резидентный прокси (FRAGMENT_PROXY, как у fetchers/fragment;
    трафик платный, но картинка ~45 КБ). Прокси нет или не вышло — None."""
    from config.settings import settings
    from giftnames import tme_slug
    if not settings.FRAGMENT_PROXY:
        return None
    return await _download(FRAG_GIFT.format(slug=tme_slug(name).lower()), proxy=settings.FRAGMENT_PROXY,
                           wait_s=FRAG_TIMEOUT)


async def _tme_image_url(name: str) -> str | None:
    """og:image со страницы t.me/nft/<подарок>; запоминаем — одна страница на подарок."""
    if name in _tme_urls:
        return _tme_urls[name]
    from giftnames import tme_slug
    url = None
    try:
        async with net.session().get(f"https://t.me/nft/{tme_slug(name)}", headers=net.BROWSER_UA,
                                     timeout=aiohttp.ClientTimeout(total=GIFT_TIMEOUT)) as r:
            if r.status == 200:
                m = re.search(r'og:image"\s+content="(https://[^"]+)"', await r.text())
                url = m.group(1) if m else None
                await parsehealth.note("tme_image", url is not None)
    except Exception as e:
        log.warning(f"страница t.me {name}: {type(e).__name__}")
        return None                      # сбой сети — не запоминаем, спросим в следующий раз
    _tme_urls[name] = url
    while len(_tme_urls) > TME_URLS_MAX:
        _tme_urls.popitem(last=False)
    return url


async def gift_image(url: str | None) -> Image.Image | None:
    """Картинка подарка с CDN маркета (или со страницы t.me — tme_ref); не вышло — None
    (карточка нарисует пустую рамку)."""
    if url and url.startswith(ALT):
        name, model, backdrop, symbol = [*url[len(ALT):].split("|"), "", "", ""][:4]
        if model and backdrop:                    # 15.12: собираем подарок сами — быстро и без прокси
            img = await giftart.gift(name, model, backdrop, symbol or None)
            if img is not None:
                return img
        img = await _fragment_gift(name)          # сам подарок с Fragment, а не голая модель на чёрном
        if img is not None:
            return img
        if model:
            gift = name.split(" #")[0]
            img = await gift_image(MODEL_PNG.format(gift=quote(gift), model=quote(model)))
            if img is not None:
                return img
        url = await _tme_image_url(name)
    if not url or not url.startswith("https://"):
        return None
    return await _download(url)


async def _download(url: str, proxy: str | None = None, wait_s: float = GIFT_TIMEOUT) -> Image.Image | None:
    """Скачать и открыть картинку; не вышло — None (карточка нарисует пустую рамку)."""
    try:
        async with net.session().get(url, headers=net.BROWSER_UA, proxy=proxy,
                                     timeout=aiohttp.ClientTimeout(total=wait_s)) as r:
            if r.status != 200:
                log.warning(f"картинка подарка {url[:60]}…: HTTP {r.status}")
                return None
            # читаем до конца по кускам: content.read(n) отдаёт лишь то, что уже пришло,
            # и картинка оказывалась обрезанной (13.12: на карточках были пустые рамки)
            data = bytearray()
            async for chunk in r.content.iter_chunked(65536):
                data += chunk
                if len(data) > GIFT_MAX_BYTES:
                    log.warning(f"картинка подарка {url[:60]}…: больше {GIFT_MAX_BYTES} байт")
                    return None
        img = Image.open(io.BytesIO(bytes(data)))
        img.load()
        return img.convert("RGBA") if img.mode == "P" else img   # картинка модели: палитра с прозрачностью
    except Exception as e:
        log.warning(f"картинка подарка {url[:60]}…: {type(e).__name__}: {e!r}")
        return None
