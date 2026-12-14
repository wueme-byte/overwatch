"""Floor drop: флор коллекции резко упал (13.12.2026: вынесено из watcher.py, п.2 списка улучшений).
История флора — в памяти за сутки и в базе (watches.floor_points), чтобы пережить перезапуск.
"""
import asyncio
import html
import json
import logging
import time
from decimal import Decimal


import alertcard
import watches
from alerts_text import t
from watch_match import LotIndex
from alert_compose import _buttons, _card_lot, _num
import alert_send
from alert_send import MAX_PER_USER_HOUR, MAX_PER_WATCH_HOUR
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

log = logging.getLogger("Watch")

DIP_REPEAT = tuning.DIP_REPEAT   # Floor drop: повтор не раньше, чем через 6 ч, если флор не упал ещё глубже
_floors: dict[str, list[tuple[float, Decimal]]] = {}   # коллекция → [(время, флор)] за сутки (Floor drop; копия — в базе, floor_points)


def _note_floor(name: str, floor: Decimal | None, now: float) -> bool:
    """Запомнить флор коллекции (не чаще раза в минуту, за последние сутки).
    True — точка новая: её надо записать и в базу (watches.floor_add), чтобы пережить перезапуск."""
    if floor is None:
        return False
    pts = _floors.setdefault(name, [])
    added = not pts or now - pts[-1][0] >= 60
    if added:
        pts.append((now, floor))
    while pts and now - pts[0][0] > watches.FLOOR_KEEP:
        pts.pop(0)
    return added


def load_floors(now: float | None = None) -> int:
    """После перезапуска — история флора из базы (12.12): Floor drop видит её сразу, а не копит
    заново полчаса. Возвращает, у скольких коллекций она нашлась."""
    now = now or time.time()
    for name, pts in watches.floors_since(now - watches.FLOOR_KEEP).items():
        _floors[name] = [(t, Decimal(str(f))) for t, f in pts]
    return len(_floors)


def dip_event(points: list[tuple[float, Decimal]], window: int, drop: int, now: float) -> tuple[Decimal, Decimal] | None:
    """(пик за окно, флор сейчас), если флор упал от пика на drop % и больше; иначе None.
    Истории должно быть хотя бы на половину окна (после перезапуска сервера — подождём).
    13.12.2026: падение должно продержаться — и последняя, и предыдущая точка (их пишем не чаще
    раза в минуту) ниже порога. Флор теперь — самый дешёвый лот (watch_match.floor_of), и один
    случайно дешёвый лот, который сразу купили, не должен поднимать тревогу."""
    inside = [(ts, f) for ts, f in points if now - ts <= window]
    if len(inside) < 3 or now - inside[0][0] < min(window, 3600) / 2:
        return None
    peak, cur = max(f for _, f in inside), inside[-1][1]
    held = max(inside[-1][1], inside[-2][1])      # обе последние точки внизу
    if peak > 0 and (peak - held) / peak * 100 >= drop:
        return peak, cur
    return None


async def _dip_card(w: dict, name: str, idx: LotIndex, peak: Decimal, cur: Decimal, pct: Decimal,
                    window: int, now: float) -> bytes | None:
    """Карточка Floor drop: было → стало, линия флора за окно, самый дешёвый лот сейчас."""
    try:
        if not idx.lots:
            return None
        lot = idx.lots[0]
        image = await alertcard.gift_image(lot.image_url or alertcard.alt_ref(lot.name, lot.model))
        points = [float(f) for ts, f in _floors.get(name, []) if now - ts <= window]
        words = (w.get("lang") or "en") in alertcard.CARD_LANGS
        what = t(w.get("lang"), "card_dip", window=t(w.get("lang"), f"w{window}")) if words else ""
        card = alertcard.Card("dip", f"−{pct:.1f}%", what, [_card_lot(w, lot, image)])
        return await asyncio.to_thread(alertcard.render_dip, card, _num(peak), _num(cur), points)
    except Exception as e:
        log.warning(f"карточка Floor drop {w.get('id')}: {type(e).__name__}: {e!r}")
        return None


async def _dip(w: dict, name: str, idx: LotIndex, now: float) -> None:
    p = w.get("params") or {}
    window, drop = int(p.get("window") or 3600), int(p.get("drop") or 10)
    ev = dip_event(_floors.get(name, []), window, drop, now)
    if not ev:
        return
    peak, cur = ev
    key = f"dip:{w['id']}"
    last = json.loads(await asyncio.to_thread(watches.meta_get, key) or "null")
    # тот же провал второй раз не шлём: только через DIP_REPEAT или если флор ушёл ещё на drop % ниже
    if last and now - last["t"] < DIP_REPEAT and cur > Decimal(str(last["floor"])) * (1 - Decimal(drop) / 100):
        return
    per_watch, per_user = await asyncio.to_thread(watches.messages_last_hour, w["user_id"], w["id"], now)
    if per_watch >= MAX_PER_WATCH_HOUR or per_user >= MAX_PER_USER_HOUR:
        return
    lang = w.get("lang")
    pct = (peak - cur) / peak * 100
    tname, _, icon = alertcard.tool_of("dip")
    text = (f"{icon} <b>{tname} · {alertcard.collection_emoji(name)}{html.escape(name)}</b>\n\n"
            f"📉 <b>{t(lang, 'dip_title', pct=f'{pct:.1f}', window=t(lang, f'w{window}'))}</b>\n"
            f"<blockquote>{t(lang, 'dip_line', was=_num(peak), now=_num(cur))}</blockquote>")
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, None)}
    card = await _dip_card(w, name, idx, peak, cur, pct, window, now)
    await alert_send._pace(w["user_id"])
    r = await alert_send._bot_photo({**payload, "caption": text}, card) if card else {"ok": False, "error_code": 400}
    if not r.get("ok") and r.get("error_code") == 400:          # без карточки — текстом, как раньше
        r = await alert_send._bot("sendMessage", {**payload, "text": text})
    if r.get("error_code") == 403:
        await asyncio.to_thread(watches.block_user, w["user_id"])
        return
    if not r.get("ok"):
        log.warning(f"Floor drop {w['id']}: {r.get('error_code')} {r.get('description')}")
        return
    await asyncio.to_thread(watches.meta_set, key, json.dumps({"t": now, "floor": float(cur)}))
    await asyncio.to_thread(watches.log_message, w["user_id"], w["id"], now)
    await asyncio.to_thread(watches.hit, w["id"], 1)
    await asyncio.to_thread(watches.log_hits, w["id"], w["user_id"],
                            [(f"{name} floor −{pct:.1f}%", float(cur), "", "")], now)
