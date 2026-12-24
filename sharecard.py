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

from alertcard import _download, _logo, _rgb, _spaced, _spaced_len, alt_ref, chakra, gift_image, mono

PALETTE = ["#34e07a", "#a78bfa", "#38bdf8", "#ffb547", "#f472b6", "#2dd4bf", "#f87171", "#facc15"]  # как fmt.js
GREEN = (52, 224, 122)
RED = (248, 113, 113)
BG = (6, 9, 8)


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
    collections: int = 0                 # сколько коллекций (на кольце — все)
    change_ton: float | None = None      # прибыль/убыток за 7 дней в GRAM, как в Portfolio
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


# ── кольцо как в приложении (15.12.2026, Portfolio/AssetRing.jsx + ringLayout.js) ───────────────
# Владелец: карточка «поделиться» выглядела «совсем не то» — 7 коллекций и серый «остальные».
# Теперь то же, что человек видит в Portfolio: все коллекции, цвет — фон самого дорогого подарка,
# картинки по орбите в два ряда с линией к куску, сумма в $ у каждого куска, шкала и прицел.
# Размеры приложения (кольцо ~360 px) умножены на K.
MIN_ARC, TRUE_SHARE, OUTSIDE_MAX = 32, 0.25, 12
ON_RING, ORBIT_BIG = 22, 28


def _lum(hexcolor: str) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(hexcolor)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def slice_color(center: str | None, i: int) -> tuple[int, int, int]:
    """Как fmt.giftColor: цвет фона подарка; тёмный фон не виден на тёмном — цвет палитры по порядку."""
    if center and len(center) == 7 and center.startswith("#") and _lum(center) > 0.12:
        return _rgb(center)
    return _rgb(PALETTE[i % len(PALETTE)])


def fmt_usd(v: float) -> str:
    if v >= 1e6:
        return f"${v / 1e6:.1f}M"
    if v >= 1e3:
        return f"${v / 1e3:.1f}K"
    return f"${round(v):,}"


def segments(slices: list[Slice], C: float, usd: float | None) -> tuple[list[dict], float]:
    """Как ringLayout.ringSegments (режим VALUE): каждому куску minL, остаток — по долям."""
    units = sum(s.value for s in slices) or 1
    active = sum(1 for s in slices if s.value > 0) or 1
    min_l = min(MIN_ARC, C * (1 - TRUE_SHARE) / active)
    spare = C - min_l * active
    out = []
    for i, s in enumerate(slices):
        out.append({"s": s, "col": slice_color(s.bg, i),
                    "len": (min_l + spare * s.value / units) if s.value > 0 else 0,
                    "label": fmt_usd(s.value * usd) if usd else f"×{s.count}"})
    return out, min_l


def _rot_text(img: Image.Image, text: str, font, color, angle: float, at: tuple[float, float]):
    """Текст, повёрнутый на angle (градусы, против часовой — как в PIL), серединой в точке at."""
    w = int(ImageDraw.Draw(img).textlength(text, font=font)) + 6
    h = int(font.size * 1.5)
    t = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((w / 2, h / 2), text, font=font, fill=color, anchor="mm")
    r = t.rotate(angle, resample=Image.BICUBIC, expand=True)
    img.paste(r, (round(at[0] - r.width / 2), round(at[1] - r.height / 2)), r)


@dataclass(frozen=True)
class Ring:
    """Размеры кольца Portfolio (как в приложении: рисунок 360×360, K — во сколько раз крупнее)."""
    cx: int
    cy: int
    K: float
    R: float                   # радиус середины кольца
    W: float                   # толщина

    @property
    def C(self) -> float:
        return 2 * math.pi * self.R

    def at(self, radius: float, rad: float) -> tuple[float, float]:
        return self.cx + radius * math.cos(rad), self.cy + radius * math.sin(rad)

    def line(self, thick: float = 1) -> int:
        return max(1, round(thick * self.K))


def _app_ring(img: Image.Image, cx: int, cy: int, S: float, slices: list[Slice], usd: float | None) -> float:
    """Кольцо Portfolio. Возвращает радиус внутреннего тёмного круга (центр — туда)."""
    K = S / 360
    ring = Ring(cx, cy, K, S / 2 - 54 * K, 16 * K)
    segs, min_l = segments(slices, ring.C, usd)
    gap = 3 * K if len(segs) > 1 else 0
    _ring_arcs(img, ring, segs, gap)
    d = ImageDraw.Draw(img, "RGBA")
    inner = _ring_scale(d, ring)
    n = len(segs)
    pic = (56 if n <= 2 else 50 if n <= 4 else 44 if n <= 8 else 34) * K
    # картинки: все на куске или все на орбите (как в приложении)
    orbit = any(sg["s"].image is not None and min(pic, sg["len"] - gap - 2) < ON_RING * K for sg in segs)
    _ring_images(img, d, ring, segs, gap, min_l, pic, orbit)
    # подписи $: снаружи, если коллекций мало и всё помещается; иначе — по радиусу внутри кольца
    r_out = ring.R + ring.W / 2 + pic / 2 + 14 * K
    if n <= OUTSIDE_MAX and all(sg["len"] == 0 or sg["len"] * r_out / ring.R >= (len(sg["label"]) * 6.6 + 16) * K + 4 for sg in segs):
        _labels_outside(d, ring, segs, 0 if orbit else pic)
    else:
        _labels_inside(img, d, ring, segs)
    return inner


def _ring_arcs(img: Image.Image, ring: Ring, segs: list[dict], gap: float) -> None:
    """Пунктир снаружи, дорожка и куски: сначала размытая копия (свечение), потом чёткие.
    Записывает в каждый кусок mid — угол его середины (0 — вверху, по часовой)."""
    K, R, W = ring.K, ring.R, ring.W
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(0, 360, 2):
        d.point(ring.at(R + W / 2 + 10 * K, math.radians(i)), fill=(52, 224, 122, 70))
    SS = 2
    size = int((R + W) * 2 * SS + 40)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    c = size / 2
    box = (c - R * SS, c - R * SS, c + R * SS, c + R * SS)
    ld.ellipse(box, outline=(255, 255, 255, 13), width=int(W * SS))
    at = 0.0
    for sg in segs:
        if sg["len"] > gap:
            a0 = -90 + (at + gap / 2) / ring.C * 360
            a1 = -90 + (at + sg["len"] - gap / 2) / ring.C * 360
            ld.arc(box, a0, a1, fill=(*sg["col"], 255), width=int(W * SS))
        sg["mid"] = (at + sg["len"] / 2) / ring.C * 360
        at += sg["len"]
    layer = layer.resize((size // SS, size // SS), Image.LANCZOS)
    glow = layer.filter(ImageFilter.GaussianBlur(6 * K))
    glow.putalpha(glow.getchannel("A").point(lambda v: int(v * 0.55)))
    corner = round(ring.cx - layer.width / 2), round(ring.cy - layer.height / 2)
    img.paste(glow, corner, glow)
    img.paste(layer, corner, layer)


def _ring_scale(d: ImageDraw.ImageDraw, ring: Ring) -> float:
    """Шкала по краю (72 деления, каждое шестое длиннее), тёмный круг внутри и прицел. → радиус круга."""
    K, R, W, cx, cy = ring.K, ring.R, ring.W, ring.cx, ring.cy
    r1 = R + W / 2 + 24 * K
    for i in range(72):
        a, big = i / 72 * 2 * math.pi, i % 6 == 0
        d.line((*ring.at(r1, a), *ring.at(r1 + (9 if big else 4) * K, a)),
               fill=(52, 224, 122, 150 if big else 64), width=ring.line())
    ri = R - W / 2 - 8 * K
    d.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), fill=(8, 10, 14, 230), outline=(52, 224, 122, 64), width=ring.line())
    e, L = R - W / 2 - 6 * K, 14 * K
    for x0, y0, x1, y1 in ((cx, cy - e, cx, cy - e + L), (cx, cy + e, cx, cy + e - L),
                           (cx - e, cy, cx - e + L, cy), (cx + e, cy, cx + e - L, cy)):
        d.line((x0, y0, x1, y1), fill=(52, 224, 122, 150), width=ring.line(1.5))
    return ri


def _ring_images(img: Image.Image, d: ImageDraw.ImageDraw, ring: Ring, segs: list[dict], gap: float, min_l: float,
                 pic: float, orbit: bool) -> None:
    """Картинки подарков: на куске кольца или (orbit) на двух рядах снаружи, с линией к своему куску."""
    K, R, W = ring.K, ring.R, ring.W
    row_i = 0
    for sg in segs:
        if sg["len"] <= 0:
            continue
        rad = math.radians(sg["mid"] - 90)
        fit = min(pic, sg["len"] - gap - 2)
        on_ring = not orbit and fit >= ON_RING * K
        if on_ring:
            o, r_img = fit, R
        else:
            row = row_i % 2
            row_i += 1
            r_img = R + W / 2 + (31 if row else 14) * K
            o = max(0, min(ORBIT_BIG * K, (sg["len"] + min_l) * r_img / R - 3 * K, (ORBIT_BIG if row else 24) * K))
        if o < 11 * K or sg["s"].image is None:
            continue
        if not on_ring:
            d.line((*ring.at(R + W / 2, rad), *ring.at(r_img - o / 2, rad)), fill=(*sg["col"], 140), width=ring.line())
        x, y = ring.at(r_img, rad)
        t = max(4, round(o))
        g = sg["s"].image.convert("RGB").resize((t, t), Image.LANCZOS)
        m = Image.new("L", (t, t), 0)
        ImageDraw.Draw(m).ellipse((0, 0, t - 1, t - 1), fill=255)
        r = t / 2 + ring.line(1.5)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*sg["col"], 255))
        img.paste(g, (round(x - t / 2), round(y - t / 2)), m)


def _labels_outside(d: ImageDraw.ImageDraw, ring: Ring, segs: list[dict], pic: float) -> None:
    K = ring.K
    rc = ring.R + ring.W / 2 + max(pic, 14 * K) / 2 + 30 * K
    f = mono(round(11 * K), 700)
    for sg in segs:
        if sg["len"] <= 0:
            continue
        x, y = ring.at(rc, math.radians(sg["mid"] - 90))
        tw = d.textlength(sg["label"], font=f)
        d.rounded_rectangle((x - tw / 2 - 8 * K, y - 9 * K, x + tw / 2 + 8 * K, y + 9 * K), 9 * K,
                            fill=(8, 10, 14, 230), outline=(*sg["col"], 140), width=ring.line())
        d.text((x, y), sg["label"], font=f, fill=(*sg["col"], 255), anchor="mm")


def _labels_inside(img: Image.Image, d: ImageDraw.ImageDraw, ring: Ring, segs: list[dict]) -> None:
    """Строка по радиусу: от внутреннего края кольца к центру; на левой половине развёрнута."""
    K = ring.K
    r_lab = ring.R - ring.W / 2 - 5 * K
    for sg in segs:
        room = sg["len"] * r_lab / ring.R
        if sg["len"] <= 0 or room < 7.5 * K:
            continue
        font = mono(round(max(7, min(10.5, room / K - 1.5)) * K), 700)
        deg = sg["mid"]
        mid_r = r_lab - d.textlength(sg["label"], font=font) / 2 - 2 * K
        turn = -(deg - 90) + (180 if deg > 180 else 0)
        _rot_text(img, sg["label"], font, (*sg["col"], 255), turn, ring.at(mid_r, math.radians(deg - 90)))


def _fmt_ton(v: float) -> str:
    """Как fmt.fmtTon: 3,573 / 209 / 12.5."""
    return f"{round(v):,}" if v >= 1000 else (f"{v:.0f}" if v >= 100 else f"{v:.1f}")


def _center(img, d, cx, cy, p: Portfolio, ri: float, K: float):
    """Центр как в Portfolio: сумма с логотипом GRAM, ≈ $, «N NFT · TOTAL», прибыль за 7 дней."""
    txt = _fmt_ton(p.total)
    ctr_w = (ri - 36 * K) * 2
    big = min(40 * K, (ctr_w - 6) / (len(txt) * 0.6 + 0.7)) * 1.05
    f = chakra(round(big))
    logo = _logo(round(big * 0.7))
    tw = d.textlength(txt, font=f)
    w = tw + (logo.width + big * 0.18 if logo else 0)
    lines_h = big + (big * 0.42 if p.usd else 0) + big * 0.36 + (big * 0.6 if p.change_pct is not None else 0)
    y = cy - lines_h / 2
    d.text((cx - w / 2, y), txt, font=f, fill=(255, 255, 255))
    if logo:
        img.paste(logo, (round(cx - w / 2 + tw + big * 0.18), round(y + big * 0.22)), logo)
    y += big * 1.12
    if p.usd:
        fu = mono(round(big * 0.36), 600)
        d.text((cx, y), f"≈ ${p.usd:,.0f}", font=fu, fill=(200, 208, 216), anchor="mt")
        y += big * 0.48
    fl = mono(round(big * 0.24), 700)
    lab = f"{p.nft} NFT · TOTAL"
    _spaced(d, (cx - _spaced_len(d, lab, fl, 3) / 2, y), lab, fl, (124, 133, 147), 3)
    y += big * 0.42
    if p.change_pct is not None:
        up = p.change_pct >= 0
        col = GREEN if up else RED
        sign = "+" if up else "−"
        a = f"{sign}{_fmt_ton(abs(p.change_ton))}" if p.change_ton is not None else ""
        b = f"{sign}{abs(p.change_pct):.2f}%"
        fa, fb, fd = chakra(round(big * 0.42)), mono(round(big * 0.36), 800), mono(round(big * 0.26), 700)
        wa = d.textlength(a, font=fa) if a else 0
        wb = d.textlength(b, font=fb)
        wd = d.textlength("7D", font=fd)
        pad, sp, h = big * 0.18, big * 0.16, big * 0.56
        x = cx - (wa + (sp if a else 0) + wb + pad * 2 + sp + wd) / 2
        if a:
            d.text((x, y + h / 2), a, font=fa, fill=(*col, 255), anchor="lm")
            x += wa + sp
        d.rounded_rectangle((x, y, x + wb + pad * 2, y + h), h * 0.22, fill=(*col, 255))
        d.text((x + pad, y + h / 2), b, font=fb, fill=(6, 12, 8), anchor="lm")
        x += wb + pad * 2 + sp
        d.text((x, y + h / 2), "7D", font=fd, fill=(150, 160, 170), anchor="lm")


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
    S, cy = 770, 492
    ri = _app_ring(img, w // 2, cy, S, p.slices, (p.usd / p.total) if p.usd and p.total else None)
    d = ImageDraw.Draw(img, "RGBA")
    _center(img, d, w // 2, cy, p, ri, S / 360)
    fs = mono(26, 700)
    line = f"{p.nft} NFT · {p.collections or len(p.slices)} COLLECTIONS"
    _spaced(d, (w / 2 - _spaced_len(d, line, fs, 4) / 2, 888), line, fs, (255, 255, 255, 120), 4)
    _cta(d, w, 934, p, 80)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


THUMB_PAR = 8          # картинок подарков качаем одновременно
THUMB_WAIT = 4         # с — одна картинка через прокси


async def _thumb(g: dict, sem: asyncio.Semaphore) -> Image.Image | None:
    """Картинка самого подарка (как в Portfolio): маленькая с Fragment через прокси (~20 КБ; Fragment
    отвечает нашему серверу 403 напрямую); не вышло — подарок, собранный из модели, фона и символа."""
    from config.settings import settings
    async with sem:
        if settings.FRAGMENT_PROXY and g.get("slug"):
            im = await _download(f"https://nft.fragment.com/gift/{g['slug'].lower()}.medium.jpg",
                                 proxy=settings.FRAGMENT_PROXY, wait_s=THUMB_WAIT)
            if im is not None:
                return im
        return await gift_image(alt_ref(f"{g.get('title')} #{g.get('number')}", g.get("model"),
                                        g.get("backdrop"), g.get("symbol")))


async def from_hq(data: dict, username: str) -> Portfolio:
    """Портфель для карточки из ответа hq.get_hq: все коллекции (как fmt.collectionSlices), дорогие
    первыми; картинка и цвет куска — самый дорогой подарок коллекции."""
    by: dict[str, Slice] = {}
    top: dict[str, dict] = {}
    for g in data.get("gifts", []):
        k = g.get("collection") or g.get("title") or "?"
        s = by.setdefault(k, Slice(k, 0.0, 0))
        s.value += g.get("floor_ton") or 0
        s.count += 1
        if (g.get("floor_ton") or 0) > ((top.get(k) or {}).get("floor_ton") or -1):
            top[k] = g
    slices = sorted(by.values(), key=lambda s: -s.value)
    sem = asyncio.Semaphore(THUMB_PAR)
    images = await asyncio.gather(*(_thumb(top[s.name], sem) for s in slices), return_exceptions=True)
    for s, im in zip(slices, images, strict=True):
        s.image = None if isinstance(im, BaseException) else im
        s.bg = top[s.name].get("center")
    total = data.get("total_ton") or 0
    rate = data.get("ton_usd")
    ch = data.get("change") or {}
    pct = ch.get("pct")
    delta = total - total / (1 + pct / 100) if pct is not None and pct > -100 else None
    return Portfolio(username=username, total=total, usd=total * rate if rate else None,
                     change_pct=pct, nft=len(data.get("gifts", [])), slices=slices,
                     collections=len(slices), change_ton=delta)
