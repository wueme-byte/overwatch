"""Из чего состоит уведомление: подпись под карточкой, главная цифра, правило инструмента и
описание картинки-карточки (13.12.2026: вынесено из watcher.py, п.2 списка улучшений).
Только вычисления — без сети; рисует и отправляет alert_send.py.
"""
import hashlib
import html
import logging
import time
from dataclasses import dataclass
from decimal import Decimal


import alertcard
from giftnames import tme_slug
from alerts_text import t
from models import NFTListing
from watch_match import by_bg, context, LotIndex, number_of
from usual import Usual
import clicks
from config import tuning
from config.settings import settings

log = logging.getLogger("Watch")

CUR = alertcard.CUR               # как называем монету в сообщениях (13.12: GRAM — просьба владельца)
MODEL_LEAD_PCT = 1                # Sniper: флор модели — главная причина, только если дешевле него хотя бы на 1 %
APP_LINK = "https://t.me/Overwatch_Gifts_bot?startapp={param}&mode=fullscreen"


def _num(d: Decimal) -> str:
    return f"{d.quantize(Decimal('0.01')).normalize():f}"


def _gram(d: Decimal) -> str:
    """Цена в подписи сообщения: «200 💎 GRAM» (14.12.2026: голое «200» было непонятно, в чём)."""
    return f"{_num(d)} 💎 GRAM"


def _condition(w: dict, lot: NFTListing, ctx: dict) -> str:
    lang = w.get("lang")
    if w.get("tool") == "model" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_gram(floor))
    if "vs_backdrop" in ctx:
        pct, floor = ctx["vs_backdrop"]
        bg = html.escape(lot.attributes.get("Backdrop") or "")
        return t(lang, "vs_black", pct=f"{pct:+.1f}", floor=_gram(floor), bg=bg)
    if w.get("tool") == "rares" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return (t(lang, "rare", rarity=html.escape(ctx.get("rarity") or "?")) + "\n"
                + t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_gram(floor)))
    if w.get("tool") == "arb" and "arb" in ctx:
        market, floor, pct = ctx["arb"]
        return t(lang, "arb", m=market, floor=_num(floor), pct=f"{pct:+.1f}")
    if w.get("tool") == "numbers":
        return t(lang, "special", n=number_of(lot), p=_num(Decimal(str((w.get("params") or {}).get("max_price") or 0))))
    if w["mode"] == "cheaper" and w["price"] is not None:
        was = Decimal(str(w["price"]))
        return t(lang, "cheaper", was=_gram(was), pct=f"{(lot.price_ton - was) / was * 100:.1f}")
    if w["mode"] == "price" and w["price"] is not None:
        return t(lang, "your_price", p=_gram(Decimal(str(w["price"]))))
    return t(lang, "new_listing")


def _model_leads(w: dict, lot: NFTListing, ctx: dict) -> bool:
    """Sniper: скидка к флору модели больше, чем к цене слежки, — она и главная (13.12.2026: на
    карточке было «−0.1% дешевле 546.73», а в тексте ниже «−10.5% от флора модели» — разное)."""
    if w.get("tool", "sniper") != "sniper" or "vs_model" not in ctx or ctx["vs_model"][0] > -MODEL_LEAD_PCT:
        return False                            # почти как флор модели («−0.0%») — не выгода, не главное
    if w.get("mode") == "cheaper" and w.get("price"):
        was = Decimal(str(w["price"]))
        return ctx["vs_model"][0] < (lot.price_ton - was) / was * 100
    return True


def _why(w: dict, ctx: dict) -> str:
    """Строка «почему это интересно» (шаг 7): у поиска — флор модели и сколько таких в продаже,
    у Model floor — сколько таких в продаже (флор уже в условии)."""
    lang, parts = w.get("lang"), []
    if w.get("tool", "sniper") == "sniper" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        parts.append(t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_gram(floor)))
    if w.get("tool") in ("rares", "numbers") and "vs_floor" in ctx:     # насколько это близко к обычным лотам
        pct, floor = ctx["vs_floor"]
        parts.append(t(lang, "vs_floor", pct=f"{pct:+.1f}", floor=_gram(floor)))
    if w.get("tool") not in ("black", "rares", "arb", "numbers") and ctx.get("on_sale"):
        parts.append(t(lang, "on_sale", n=ctx["on_sale"]))
    return "\n".join(parts) if w.get("tool") == "rares" else " · ".join(parts)


def _open_url(w: dict, lot: NFTListing) -> str:
    """«Открыть лот»: через наш сервер (clicks.go_link — считаем переход), если включено для всех
    (tuning.CLICKS_ALL) или это владелец; иначе прямая ссылка маркета, как раньше (14.12.2026)."""
    url = lot.listing_url
    if (tuning.CLICKS_ALL or w.get("user_id") == settings.ADMIN_CHAT_ID) and clicks.safe_target(url):
        return clicks.go_link(url, lot.marketplace.value, w.get("collection", ""), w.get("id", 0))
    return url


def lot_ref(addr: str) -> str:
    """Короткая ссылка на лот: «Открыть в Overwatch» (startapp=l<ref>) и кнопки старых сообщений (TARGET)."""
    return hashlib.sha1(addr.encode()).hexdigest()[:12]


EYE_PREFIX = "https://t.me/nft/"


def eye_button(name: str | None, lang: str | None) -> dict | None:
    """Кнопка «👁 Показать подарок»: открывает подарок в Telegram (t.me/nft/HoarseHorse-5774). Без номера — None."""
    return {"text": t(lang, "btn_gift"), "url": EYE_PREFIX + tme_slug(name)} if name and "#" in name else None


def _buttons(w: dict, lot: NFTListing | None) -> dict:
    lang = w.get("lang")
    # 14.12: есть лот — приложение открывается на нём самом (Search: его коллекция, модель и фон,
    # карточка в центре и подсвечена; StartParam.jsx, startapp=l<ref>); нет — на поиске слежки
    param = f"l{lot_ref(lot.nft_address)}" if lot and lot.nft_address else f"w{w['id']}"
    open_app = {"text": t(lang, "btn_app"), "url": APP_LINK.format(param=param), "style": "primary"}
    # цвет кнопок (style, Bot API 9.4): «открыть лот» — зелёная, «Открыть в Overwatch» — синяя, «остановить» — красная
    rows = [[{"text": t(lang, "btn_open"), "url": _open_url(w, lot), "style": "success"}, open_app] if lot else [open_app]]
    # второй ряд: «остановить». 14.12 владелец: «Пауза 1 ч» и «Не интересно» лишние; 15.12 — и TARGET
    # (цель ставят в приложении). Старые сообщения с этими кнопками работают (bot/watch_buttons.py)
    rows.append([{"text": t(lang, "btn_stop"), "callback_data": f"w:s:{w['id']}", "style": "danger"}])
    # третий ряд (15.12, идея владельца, как глазик в приложении): «👁 Показать подарок» — t.me/nft/…,
    # Telegram показывает сам подарок поверх чата
    if lot and (eye := eye_button(lot.name, lang)):
        rows.append([eye])
    # 25.12 (владелец): трейдер первым делом смотрит, за сколько такие продавались, — сразу открываем историю
    if lot and lot.model and lot.nft_address:
        rows.append([{"text": t(lang, "btn_sales"), "url": APP_LINK.format(param=f"h{lot_ref(lot.nft_address)}")}])
    return {"inline_keyboard": rows}


def _pct_of(value) -> float | None:
    """«3%» → 3.0; «Rare» (крафтовая модель) и мусор — None."""
    v = str(value or "").strip()
    try:
        return float(v[:-1]) if v.endswith("%") else None
    except ValueError:
        return None


def rarity_bits(rarity: dict | None, model: str | None) -> tuple[str, str]:
    """(редкость модели «2%», все проценты редкости коллекции: «1% · (<b>2%</b>) · 3%» — процент лота в скобках).
    15.12.2026, выбор владельца: видно, к какой категории редкости относится лот. Нет данных — пустые строки."""
    tiers = sorted({p for m, v in (rarity or {}).items() if not m.startswith("__") and (p := _pct_of(v)) is not None})
    mine = _pct_of((rarity or {}).get(model or ""))
    if mine is None:
        return "", ""
    row = " · ".join(f"(<b>{p:g}%</b>)" if p == mine else f"{p:g}%" for p in tiers)
    return f"{mine:g}%", row


def _rarest_models(idx: LotIndex, limit: int = 3) -> str:
    """«Uncle Sam 0.5%, Stan Lee 0.6% +2» — модели двух самых редких категорий (как берёт Rares)."""
    tiers = idx.rarest(2)
    models = sorted(((str(r).strip(), m) for m, r in idx.rarity.items() if str(r).strip() in tiers),
                    key=lambda x: (float(x[0].rstrip("%")), x[1]))
    shown = ", ".join(f"{m} {r}" for r, m in models[:limit])
    return shown + (f" +{len(models) - limit}" if len(models) > limit else "")


def _caption(w: dict, lots: list[NFTListing], idx: LotIndex | None = None, checked: bool = False,
             also: list[str] | None = None, sold: list | None = None, worth: dict[str, Usual] | None = None) -> str:
    """Подпись под карточкой — блоками, чтобы читалось с одного взгляда (13.12.2026, просьба владельца):
    шапка (инструмент · коллекция) / модель и лот / крупно цена / в рамке — почему пришло / пометки.
    Сводка: шапка и заголовок / пояснение / в рамке — лоты, по строке на каждый."""
    lang = w.get("lang")
    name, _, icon = alertcard.tool_of(w.get("tool"))
    head = f"{icon} <b>{name} · {alertcard.collection_emoji(w['collection'])}{html.escape(w['collection'])}</b>"
    if len(lots) == 1:
        lot = lots[0]
        ctx = context(w, lot, idx) if idx else {}
        bg = lot.attributes.get("Backdrop")
        model = (alertcard.model_emoji(w["collection"], lot.model) + f"<b>{html.escape(lot.model)}</b>"
                 if lot.model else f"<b>{html.escape(lot.name)}</b>")
        reasons = [_condition(w, lot, ctx), _why(w, ctx)]
        if _model_leads(w, lot, ctx):
            reasons.reverse()                       # главная причина — первой, как на карточке
        reasons = [x for x in reasons if x]
        mine, tiers = rarity_bits(idx.rarity if idx else None, lot.model)
        blocks = [head,
                  model + (f" · {mine}" if mine else "") + (f" · {html.escape(bg)}" if bg else "")
                  + (f"\n{html.escape(lot.name)}" if lot.model else ""),
                  f"💎 <b>{_num(lot.price_ton)} {CUR}</b> · {lot.marketplace.value}"]
        if avg := _average(lang, (worth or {}).get(lot.nft_address)):
            blocks[-1] += f"\n📊 {avg[0].upper()}{avg[1:]}"
        if reasons:
            blocks.append("<blockquote>" + "\n".join(reasons) + "</blockquote>")
        if tiers and w.get("tool") == "rares":
            # все категории редкости — только у Rares (он и ищет редкое); у остальных хватает «· 2%» у модели
            blocks.append(f"{t(lang, 'rarity_tiers')}:\n{tiers}")
        if line := sold_line(lang, lot.model, sold):      # шаг 11: за сколько модель недавно продавалась и как давно последняя
            blocks.append(line)
        # 15.12 владелец: «⚡ нашли через N с после выставления» и «✓ цена проверена только что» — убраны
        if also:            # лот нашли и другие слежки человека (шаг 4): одно сообщение вместо нескольких
            names = " · ".join(f"{alertcard.tool_of(x)[2]} {alertcard.tool_of(x)[0]}" for x in also)
            blocks.append(f"<b>{t(lang, 'also', list=names)}</b>")
        return "\n\n".join(blocks)
    blocks = [f"{head}\n<b>{t(lang, 'new_many', n=len(lots))}</b>"]
    if w.get("tool") == "rares" and idx:
        rarest = _rarest_models(idx)
        if rarest:
            blocks.append(f"🔹 {t(lang, 'rarest')}: {html.escape(rarest)}")
    rows = []
    for lot in lots[:5]:
        r = idx.rarity.get(lot.model or "") if idx else None
        n = number_of(lot)
        what = html.escape(lot.model or lot.name) + (f" {html.escape(str(r))}" if r else "") + (f" · #{n}" if n else "")
        rows.append(f"{alertcard.model_emoji(w['collection'], lot.model)}{what}"
                    f" — <b>{_num(lot.price_ton)} {CUR}</b> · {lot.marketplace.value}")
    blocks.append("<blockquote>" + "\n".join(rows) + "</blockquote>"
                  + (f"\n{t(lang, 'more', n=len(lots) - 5)}" if len(lots) > 5 else ""))
    return "\n\n".join(blocks)


def sold_line(lang: str | None, model: str | None, sold: list | None) -> str:
    """«🧾 продажи Hellspawn: 50 · 71.5 · 50 GRAM · последняя 4 ч назад»; продаж не знаем — пусто."""
    if not (sold and model):
        return ""
    return "🧾 " + t(lang, "sales", model=html.escape(model), list=" · ".join(_num(p) for p, _ in sold), ago=_ago(lang, sold[0][1]))


def _average(lang: str | None, u: Usual | None) -> str:
    """«средняя цена продаж 48 GRAM · за неделю: 3» (usual.py); продаж мало или не узнали — ничего не пишем."""
    if u is None or u.price is None:
        return ""
    p = _num(u.price.quantize(Decimal("1" if u.price >= 100 else "0.1")))      # оценка — без лишних знаков
    return t(lang, "avg", p=p) + (" · " + t(lang, "avg_week", n=u.week) if u.week else "")


def _ago(lang: str | None, ts: float) -> str:
    """«3 ч назад» / «2 дн. назад» на языке человека."""
    s = max(0, time.time() - ts)
    if s < 3600:
        return t(lang, "ago_m", n=max(1, int(s // 60)))
    if s < 86400:
        return t(lang, "ago_h", n=int(s // 3600))
    return t(lang, "ago_d", n=int(s // 86400))


def _pct(x) -> str:
    """«−19.0%» с настоящим минусом (на карточке дефис выглядит обрубком)."""
    return f"{x:+.1f}%".replace("-", "−")


def _headline(w: dict, lot: NFTListing, ctx: dict) -> tuple[str, str]:
    """Главная цифра карточки и пояснение к ней (на языке человека)."""
    lang, tool = w.get("lang"), w.get("tool", "sniper")
    if tool == "arb" and "arb" in ctx:
        market, _, pct = ctx["arb"]
        return _pct(pct), t(lang, "card_arb", m=market)
    if tool == "rares" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return _pct(pct), t(lang, "card_rare", rarity=str(ctx.get("rarity") or "?"), floor=_num(floor))
    if "vs_backdrop" in ctx:
        pct, floor = ctx["vs_backdrop"]
        return _pct(pct), t(lang, "card_black", floor=_num(floor), bg=lot.attributes.get("Backdrop") or "")
    if tool == "numbers":
        n = number_of(lot)
        p = Decimal(str((w.get("params") or {}).get("max_price") or 0))
        return (f"#{n}" if n else "#"), t(lang, "card_number", p=_num(p))
    if _model_leads(w, lot, ctx):
        pct, floor = ctx["vs_model"]
        return _pct(pct), t(lang, "card_model", floor=_num(floor))
    if tool == "sniper" and w.get("mode") == "cheaper" and w.get("price"):
        was = Decimal(str(w["price"]))
        return _pct((lot.price_ton - was) / was * 100), t(lang, "card_cheaper", was=_num(was))
    if "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return _pct(pct), t(lang, "card_model", floor=_num(floor))
    if tool == "sniper" and w.get("mode") == "price" and w.get("price"):
        return f"≤ {_num(Decimal(str(w['price'])))}", t(lang, "card_your", p=_num(Decimal(str(w["price"]))))
    return "NEW", t(lang, "card_new")


def _card_lot(w: dict, lot: NFTListing, image) -> alertcard.Lot:
    n = number_of(lot)
    sub = " · ".join(x for x in (lot.attributes.get("Backdrop"), lot.attributes.get("Symbol")) if x)
    return alertcard.Lot(collection=w["collection"], number=f"#{n}" if n else lot.name, model=lot.model or "",
                         sub=sub, price=_num(lot.price_ton), market=lot.marketplace.value, image=image)


def _criterion(w: dict, idx: LotIndex | None) -> str:
    """Правило инструмента для карточки сводки («самые редкие: Uncle Sam 0.5%…»)."""
    lang, tool = w.get("lang"), w.get("tool", "sniper")
    if tool == "rares":
        return t(lang, "card_crit_rares", list=_rarest_models(idx)) if idx else ""
    if tool == "numbers":
        return t(lang, "card_crit_numbers", p=_num(Decimal(str((w.get("params") or {}).get("max_price") or 0))))
    if tool == "model" and by_bg(w):
        return t(lang, "card_crit_backdrop")
    return t(lang, f"card_crit_{tool}") if tool in ("sniper", "model", "arb", "black") else ""



@dataclass
class CardSpec:
    key: str                  # одинаковый ключ — одинаковая картинка
    kind: str                 # "lot" | "summary"
    card: alertcard.Card      # без картинок подарков (их качаем, только если рисуем)
    urls: list


def _card_spec(w: dict, lots: list[NFTListing], idx: LotIndex | None, worth: dict[str, Usual] | None = None) -> CardSpec:
    """Что будет на карточке — без рисования и без скачивания картинок."""
    shown = lots[:4]
    cards = [_card_lot(w, lot, None) for lot in shown]
    words = (w.get("lang") or "en") in alertcard.CARD_LANGS
    if len(lots) == 1:
        big, what = _headline(w, lots[0], context(w, lots[0], idx) if idx else {})
        more = _average(w.get("lang"), (worth or {}).get(lots[0].nft_address)) if words else ""
        kind, card = "lot", alertcard.Card(w.get("tool", "sniper"), big, what if words else "", cards, more=more)
    else:
        for lot, c in zip(shown, cards, strict=True):
            r = idx.rarity.get(lot.model or "") if idx else None
            c.note = f"{lot.model} · {r}" if lot.model and r else (lot.model or "")
        title = t(w.get("lang"), "card_new_many", n=len(lots)) if words else ""
        kind, card = "summary", alertcard.Card(w.get("tool", "sniper"), "", _criterion(w, idx) if words else "",
                                               cards, total=len(lots), title=title)
    # у лотов Telegram своей картинки нет, у многих лотов Portals она на Fragment (сервер получает 403)
    urls = [alertcard.lot_image_ref(lot) for lot in shown]
    key = hashlib.sha1(repr((kind, card, urls)).encode()).hexdigest()
    return CardSpec(key, kind, card, urls)
