"""Экран состояния сервера — только для владельца (13.12.2026, вариант «Пульт»).

Одним ответом всё, по чему видно, почему что-то тормозит или опаздывает:
  * budget   — запросы к GetGems за окно 5 минут по классам (net.gg_usage): фон / слежка /
               люди, пороги классов, сколько 429 за час;
  * watches  — включённые слежки: инструмент, коллекция, возраст полной копии (когда её
               последний раз записали) и когда слежка последний раз проверила коллекцию;
  * loading  — какие коллекции грузятся прямо сейчас и сколько секунд;
  * mirror   — новая схема загрузки (mirror.py): отстаёт ли поток, какие коллекции на нём, сколько запросов
               сберегли за сегодня; None — выключена;
  * events   — лента событий GetGems (events.py): отставание и итоги сверки;
  * system   — память api и watcher, память сервера, маркет Telegram;
  * parsing  — сколько раз за сегодня разобрали / не разобрали t.me, Fragment, маркет Telegram (parsehealth);
  * people   — кто сейчас в Overwatch (presence.py: приложение отмечается раз в ~30 с), 15.12.2026;
  * overwatches — все инструменты людей: работают / выключены / на паузе, по инструментам;
  * tools_week — польза инструментов за 7 дней: сколько лотов прислал каждый и сколько из них открыли;
  * portals  — Partner API Portals: пускает ли ключ, отставание ленты, запросы за сегодня;
  * warnings — короткие предупреждения, если что-то из этого не в норме.

Пороги предупреждений — здесь, константами. Сбор только читает Redis и память процесса:
к GetGems и Telegram экран не ходит.
"""
import asyncio
import time
from datetime import datetime

import clicks
import events
import mirror
import net
import parsehealth
import presence
import ptfeed
import stats
import watches
from config.settings import settings
from fetchers import portals

BEAT_KEY = "watch:beat"      # пишет watcher._heartbeat: at, rss, col:<имя>
COPY_WARN = 10 * 60          # с — полная копия слежки старше: уведомления опаздывают (если нет потока)
COPY_STUCK = 60 * 60         # с — и с потоком копию обновляем не реже 30 мин; старше — загрузки встали
CHECK_WARN = 60              # с — слежка не проверяла коллекцию дольше
EVENTS_LAG_WARN = 120        # с — лента событий отстала
PEOPLE_MIN = 100             # людям за окно должно оставаться не меньше
PT_FEED_LAG_WARN = 60        # с — лента Portals отстала


def rss_mb() -> int:
    """Память этого процесса, МБ (Linux)."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 0


def _host_mem() -> tuple[int, int]:
    """(всего, доступно) МБ памяти сервера."""
    vals = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                vals[k] = int(v.split()[0]) // 1024
    except OSError:
        pass
    return vals.get("MemTotal", 0), vals.get("MemAvailable", 0)


async def collect(redis, orchestrator) -> dict:
    now = time.time()
    usage = await net.gg_usage(redis)
    used = sum(usage.values())
    e429 = await redis.zcount(net.GG_429_KEY, now - 3600, "+inf")

    running = await asyncio.to_thread(watches.running, now)
    cols = sorted({w["collection"] for w in running})
    pipe = redis.pipeline()
    for c in cols:
        pipe.get(orchestrator.ver_key(c))
    vers = dict(zip(cols, await pipe.execute(), strict=True))
    beat = await redis.hgetall(BEAT_KEY)
    mir = await mirror.state(redis, cols) if settings.UPDATES_LIVE else None
    live = set(mir["cols"]) if mir and mir["fresh"] else set()    # слежка видит изменения сразу (watch_lots._apply_stream)
    rows = []
    for w in sorted(running, key=lambda w: w["id"]):
        c = w["collection"]
        ver, chk = vers.get(c), beat.get(f"col:{c}")
        rows.append({"id": w["id"], "tool": w.get("tool") or "sniper", "collection": c, "live": c in live,
                     "copy_age": round(now - float(ver)) if ver else None,
                     "checked_age": round(now - float(chk)) if chk else None})

    ev_stats = {k: int(v) for k, v in (await redis.hgetall(events.STATS_KEY)).items()}
    last = await redis.get(events.LAST_KEY)
    ev = {"lag": round(now - int(last) / 1000) if last else None,
          "events": sum(v for k, v in ev_stats.items() if k.startswith("ev_") and k != "ev_unknown_collection"),
          "loads": ev_stats.get("loads", 0),
          "changes": ev_stats.get("changes", 0), "changes_seen": ev_stats.get("changes_seen", 0),
          "puts_checked": ev_stats.get("puts_checked", 0), "puts_confirmed": ev_stats.get("puts_confirmed", 0),
          "lead_sum": ev_stats.get("lead_sum", 0)}

    from fetchers.telegram import telegram_market   # здесь: процессу слежки (rss_mb) Telegram не нужен
    total, avail = _host_mem()
    system = {"api_mb": rss_mb(), "watcher_mb": int(beat.get("rss") or 0),
              "watcher_beat_age": round(now - float(beat["at"])) if beat.get("at") else None,
              "host_total_mb": total, "host_used_mb": total - avail,
              "telegram": telegram_market.enabled}

    parsing = await parsehealth.today(redis)
    try:
        click_stats = await asyncio.to_thread(clicks.summary_sync)
    except Exception:
        click_stats = None
    try:
        week = now - 7 * 86400
        sent, opened = await asyncio.to_thread(watches.hits_by_tool, week), await asyncio.to_thread(clicks.by_tool_sync, week)
        tools_week = {t: {"sent": n, "opened": opened.get(t, 0)} for t, n in sent.items()}
    except Exception:
        tools_week = {}
    here = await _people(redis, now)
    over = await asyncio.to_thread(watches.overview, now)
    pt = await _portals(redis, now)

    warnings = parsehealth.warnings(parsing)
    if gg_code := (await redis.hgetall(net.GG_DENIED_KEY)).get("code"):
        warnings.append(f"GetGems не принимает ключ ({gg_code}) — продлить оплату")
    if pt and pt.get("denied"):
        warnings.append(f"Portals не пускает по ключу: {pt['denied']}")
    if pt and pt.get("feed_lag") is not None and pt["feed_lag"] > PT_FEED_LAG_WARN:
        warnings.append(f"лента Portals отстала на {pt['feed_lag']} с")
    if mir and not mir["fresh"]:
        warnings.append("поток изменений GetGems " + (f"отстал на {mir['lag']} с" if mir["lag"] is not None else "молчит")
                        + " — слежки работают по-старому")
    for r in {r["collection"]: r for r in rows}.values():      # на коллекцию — одно, сколько бы слежек на ней ни было
        if r["copy_age"] is not None and r["copy_age"] > (COPY_STUCK if r["live"] else COPY_WARN):
            warnings.append(f"{r['collection']}: копия {r['copy_age'] // 60} мин — "
                            + ("давно не обновлялась" if r["live"] else "уведомления опаздывают"))
        if r["checked_age"] is None or r["checked_age"] > CHECK_WARN:
            warnings.append(f"{r['collection']}: слежка давно не проверяла")
    if e429:
        warnings.append(f"GetGems ответил 429 за час: {e429}")
    if net.GG_USER_CAP - used < PEOPLE_MIN:
        warnings.append(f"людям свободно только {net.GG_USER_CAP - used} запросов")
    if ev["lag"] is not None and ev["lag"] > EVENTS_LAG_WARN:
        warnings.append(f"лента событий отстала на {ev['lag']} с")
    if system["watcher_beat_age"] is None or system["watcher_beat_age"] > CHECK_WARN:
        warnings.append("процесс слежки молчит")

    return {
        "at": round(now),
        "budget": {"window": net.GG_WINDOW, "limit": 400, "used": used, **usage,
                   "caps": {"bg": net.GG_BG_CAP, "watch": net.GG_WATCH_CAP, "user": net.GG_USER_CAP},
                   "people_free": max(0, net.GG_USER_CAP - used), "e429_hour": e429},
        "watches": rows,
        "loading": [{"collection": c, "secs": round(t)} for c, t in sorted(orchestrator.loading().items(), key=lambda x: -x[1])],
        "mirror": mir,
        "events": ev,
        "system": system,
        "parsing": parsing,
        "clicks": click_stats,
        "tools_week": tools_week,
        "people": here,
        "overwatches": over,
        "portals": pt,
        "warnings": warnings,
    }


async def _people(redis, now: float) -> dict:
    """Кто сейчас в Overwatch: из Telegram — по именам (кого знает статистика), из браузера — числом."""
    rows = await presence.online(redis, now)
    tg = [r for r in rows if r[0].startswith("tg:")]
    names = await asyncio.to_thread(stats.users_sync, [v for v, _, _ in tg]) if tg else {}
    owner = f"tg:{settings.ADMIN_CHAT_ID}" if settings.ADMIN_CHAT_ID else ""
    return {"now": len(rows), "web": len(rows) - len(tg),
            "tg": [{"name": (names.get(v) or {}).get("name") or "", "username": (names.get(v) or {}).get("username") or "",
                    "me": v == owner, "where": where, "ago": ago} for v, ago, where in tg]}


async def _portals(redis, now: float) -> dict | None:
    """Portals Partner API: ключ, лента, запросы за сегодня (fetchers/portals.py, ptfeed.py)."""
    if not portals.enabled():
        return None
    denied = await redis.hgetall(portals.DENIED_KEY)
    cursor = await redis.get(ptfeed.CURSOR_KEY)
    feed = {k: int(v) for k, v in (await redis.hgetall(ptfeed.STATS_KEY) or {}).items()}
    use = await portals.usage(redis, datetime.fromtimestamp(now, portals.KYIV).strftime("%Y-%m-%d"))   # день по Киеву
    return {"denied": denied.get("code") if denied else None,
            "feed_lag": round(now - ptfeed._ts(cursor)) if cursor else None,
            "feed": feed, "requests": use.get("n", 0), "e429": use.get("e429", 0),
            "limit_day": 86400}
