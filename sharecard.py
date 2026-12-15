"""Карточка «поделиться портфелем» (14.12.2026): картинка круга Portfolio, чтобы похвастаться.

1080×1080, уходит в чат через WebApp.shareMessage (только сообщения, без историй — решение
владельца). На карточке: ник, кольцо по коллекциям (как в Portfolio, цвета те же), картинки
подарков на кольце, сумма в GRAM и в долларах, изменение за 7 дней и приглашение «а сколько
стоит твой?». Данные — тот же ответ, что видит человек в Portfolio (hq.get_hq).

Рисование синхронное (Pillow, доли секунды): вызывать через asyncio.to_thread.
Картинки подарков — alertcard.gift_image (CDN, не GetGems).
"""
import asyncio
import io
import math
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFilter

from alertcard import _logo, _rgb, _spaced, _spaced_len, alt_ref, chakra, gift_image, mono

PALETTE = ["#34e07a", "#a78bfa", "#38bdf8", "#ffb547", "#f472b6", "#2dd4bf", "#f87171", "#facc15"]  # как fmt.js
GREEN = (52, 224, 122)
RED = (248, 113, 113)
BG = (6, 9, 8)
MAX_SLICES = 8          # остальные коллекции — одним серым куском


@dataclass
class Slice:
    name: str
    value: float
    count: int
    image: Image.Image | None = None
    bg: str | None = None            # цвет фона подарка (центр) — подложка под картинку модели


@dataclass
class Portfolio:
    username: str
    total: float
    usd: float | None
    change_pct: float | None
    nft: int
    slices: list[Slice] = field(default_factory=list)
    app_link: str = "t.me/Overwatch_Gifts_bot"


def _bg(w: int, h: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (w, h), BG)
    # зелёное свечение за кольцом и «контуры отпечатка», как фон Portfolio
    glow = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow)
    cx, cy = w // 2, int(h * (0.42 if h > w else 0.47))
    for r in range(560, 0, -8):
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=int(60 * (1 - r / 560) ** 1.6))
    img.paste(Image.new("RGB", (w, h), GREEN), (0, 0), glow)
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(22):
        rx, ry = 90 + i * 46, 110 + i * 52
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(52, 224, 122, 16), width=2)
    for y in range(0, h, 4):                                   # строки «экрана»
        d.line((0, y, w, y), fill=(255, 255, 255, 5))
    return img, d


def _ring(img: Image.Image, cx: int, cy: int, R: int, W: int, slices: list[Slice], total: float):
    """Кольцо по коллекциям со свечением; картинки подарков — в середине своих кусков."""
    K = 2                                                   # рисуем вдвое крупнее — ровные края
    size = (R + W) * 2 * K + 40
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    c = size / 2
    box = (c - R * K, c - R * K, c + R * K, c + R * K)
    ld.ellipse(box, outline=(255, 255, 255, 14), width=W * K)
    a = -90.0
    mids = []
    gap = 1.4 if len(slices) > 1 else 0
    for i, s in enumerate(slices):
        sweep = 360 * s.value / total if total else 360 / len(slices)
        col = _rgb(PALETTE[i % len(PALETTE)]) if s.name != "other" else (90, 96, 108)
        ld.arc(box, a + gap / 2, a + sweep - gap / 2, fill=(*col, 255), width=W * K)
        mids.append((a + sweep / 2, col, s))
        a += sweep
    layer = layer.resize((size // K, size // K), Image.LANCZOS)
    glow = layer.filter(ImageFilter.GaussianBlur(18))
    ox, oy = cx - layer.width // 2, cy - layer.height // 2
    img.paste(glow, (ox, oy), glow)
    img.paste(layer, (ox, oy), layer)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse((cx - R + W // 2 + 14, cy - R + W // 2 + 14, cx + R - W // 2 - 14, cy + R - W // 2 - 14), fill=(5, 8, 7, 235), outline=(52, 224, 122, 70), width=2)
    # подарки на кольце (крупные куски — первыми; самые мелкие без картинки)
    t = 92
    min_gap = math.degrees(2 * math.asin(min(1, (t + 18) / (2 * R))))   # угол, который занимает картинка
    placed: list[float] = []
    for ang, col, s in mids:
        # картинка — только если не налезает на уже поставленные (мелкие куски остаются цветом)
        if s.image is None or any(abs((ang - p + 180) % 360 - 180) < min_gap for p in placed):
            continue
        placed.append(ang)
        rad = math.radians(ang)
        x, y = cx + R * math.cos(rad), cy + R * math.sin(rad)
        # картинка модели — с прозрачностью: кладём на цвет фона подарка, как в Portfolio
        tile = Image.new("RGBA", (t, t), (*_rgb(s.bg), 255) if s.bg else (8, 10, 12, 255))
        g = s.image.convert("RGBA").resize((round(t * .82), round(t * .82)), Image.LANCZOS)
        tile.alpha_composite(g, ((t - g.width) // 2, (t - g.height) // 2))
        m = Image.new("L", (t, t), 0)
        ImageDraw.Draw(m).ellipse((0, 0, t - 1, t - 1), fill=255)
        d.ellipse((x - t / 2 - 7, y - t / 2 - 7, x + t / 2 + 7, y + t / 2 + 7), fill=(8, 10, 12, 255), outline=(*col, 255), width=4)
        img.paste(tile.convert("RGB"), (round(x - t / 2), round(y - t / 2)), m)


def _center(img, d, cx, cy, p: Portfolio, big: int):
    txt = f"{p.total:,.0f}".replace(",", " ")
    f = chakra(big)
    logo = _logo(round(big * 0.62))
    w = d.textlength(txt, font=f) + (logo.width + 16 if logo else 0)
    x = cx - w / 2
    top = cy - big * 0.78
    d.text((x, top), txt, font=f, fill=(255, 255, 255))
    if logo:
        img.paste(logo, (round(x + d.textlength(txt, font=f) + 16), round(top + big * 0.34)), logo)
    y = top + big * 1.12
    if p.usd:
        u = f"≈ ${p.usd:,.0f}"
        fu = mono(40, 600)
        d.text((cx - d.textlength(u, font=fu) / 2, y), u, font=fu, fill=(200, 208, 216))
        y += 62
    if p.change_pct is not None:
        up = p.change_pct >= 0
        col = GREEN if up else RED
        s = f"{'+' if up else '−'}{abs(p.change_pct):.2f}%"
        fc, fl = mono(38, 800), mono(26, 700)
        sw = d.textlength(s, font=fc)
        lw = d.textlength("7D", font=fl)
        x0 = cx - (sw + 36 + 14 + lw) / 2
        d.rounded_rectangle((x0, y, x0 + sw + 36, y + 58), 12, fill=(*col, 255))
        d.text((x0 + 18, y + 7), s, font=fc, fill=(6, 12, 8))
        d.text((x0 + sw + 36 + 14, y + 16), "7D", font=fl, fill=(150, 160, 170))


def _header(img, d, w, p: Portfolio, y: int):
    fm = mono(30, 700)
    _spaced(d, (60, y), "OVERWATCH", fm, GREEN, 6)
    fp = chakra(30)
    _spaced(d, (60 + _spaced_len(d, "OVERWATCH", fm, 6) + 22, y), "· PORTFOLIO", fp, (255, 255, 255, 150), 5)
    fu = mono(32, 600)
    u = f"@{p.username}" if p.username else ""
    d.text((w - 60 - d.textlength(u, font=fu), y - 1), u, font=fu, fill=(255, 255, 255, 220))


def _cta(d, w, y: int, p: Portfolio, h: int = 96):
    d.rounded_rectangle((60, y, w - 60, y + h), 20, fill=(52, 224, 122, 255))
    f = chakra(36)
    t = "HOW MUCH IS YOURS WORTH?"
    _spaced(d, (w / 2 - _spaced_len(d, t, f, 3) / 2, y + h / 2 - 26), t, f, (4, 20, 10), 3)
    fl = mono(26, 600)
    d.text((w / 2 - d.textlength(p.app_link, font=fl) / 2, y + h + 18), p.app_link, font=fl, fill=(255, 255, 255, 130))


def render(p: Portfolio) -> bytes:
    w = h = 1080
    img, d = _bg(w, h)
    _header(img, d, w, p, 56)
    cy = 500
    _ring(img, w // 2, cy, 300, 58, p.slices, p.total)
    _center(img, d, w // 2, cy, p, 132)
    fs = mono(28, 700)
    line = f"{p.nft} NFT · {len([s for s in p.slices if s.name != 'other'])} COLLECTIONS"
    _spaced(d, (w / 2 - _spaced_len(d, line, fs, 4) / 2, 880), line, fs, (255, 255, 255, 120), 4)
    _cta(d, w, 930, p, 84)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


async def from_hq(data: dict, username: str) -> Portfolio:
    """Портфель для карточки из ответа hq.get_hq: куски по коллекциям (как fmt.collectionSlices),
    дорогие первыми; сверх MAX_SLICES — одним куском «other». Картинка куска — самый дорогой подарок."""
    by: dict[str, Slice] = {}
    top: dict[str, dict] = {}
    for g in data.get("gifts", []):
        k = g.get("collection") or g.get("title") or "?"
        s = by.setdefault(k, Slice(k, 0.0, 0))
        s.value += g.get("floor_ton") or 0
        s.count += 1
        top.setdefault(k, g)                      # gifts уже отсортированы — первый самый дорогой
    slices = sorted(by.values(), key=lambda s: -s.value)
    if len(slices) > MAX_SLICES:
        rest = slices[MAX_SLICES - 1:]
        slices = [*slices[:MAX_SLICES - 1], Slice("other", sum(s.value for s in rest), sum(s.count for s in rest))]
    # картинка: модель подарка (cdn.changes.tg), не вышло — превью со страницы t.me (alertcard.alt_ref);
    # Fragment нашему серверу отвечает 403
    def ref(g: dict | None) -> str | None:
        return alt_ref(f"{g.get('title')} #{g.get('number')}", g.get("model"), g.get("backdrop")) if g else None
    images = await asyncio.gather(*(gift_image(ref(top.get(s.name))) for s in slices[:7]), return_exceptions=True)
    for s, im in zip(slices, images, strict=False):
        s.image = None if isinstance(im, BaseException) else im
        s.bg = (top.get(s.name) or {}).get("center")
    total = data.get("total_ton") or 0
    rate = data.get("ton_usd")
    ch = data.get("change") or {}
    return Portfolio(username=username, total=total, usd=total * rate if rate else None,
                     change_pct=ch.get("pct"), nft=len(data.get("gifts", [])), slices=slices)
