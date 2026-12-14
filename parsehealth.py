"""Счётчики «получилось / не получилось» там, где мы читаем чужие страницы и ответы
(13.12.2026, п.13 списка улучшений после аудита).

Если t.me или Fragment поменяют разметку, сервер узнаёт об этом не по жалобам («лот сгорел по
ошибке», «пустая картинка»), а по счётчикам на пульте (status.py): доля неудач за сегодня.

  tme_page   — страница подарка t.me: поняли (жив / сгорел) или пришла заглушка;
  tme_image  — картинка со страницы t.me для лота без своей: нашли или нет;
  Fragment, Telegram — ответ маркета при полной загрузке: пришёл или ошибка.

Redis: hash parse:<день UTC> поля «<вид>:ok» / «<вид>:bad», живёт 2 суток. Запись — на удачу:
сбой Redis ничего не ломает.
"""
import logging
import time

log = logging.getLogger("Parse")
WARN_MIN = 5          # неудач за день — меньше не тревожим
WARN_SHARE = 0.3      # …и доля неудач не меньше
TTL = 2 * 86400


def _key(now: float | None = None) -> str:
    return "parse:" + time.strftime("%Y-%m-%d", time.gmtime(now or time.time()))


async def note(kind: str, ok: bool, redis=None) -> None:
    try:
        if redis is None:
            from common import redis       # здесь: common тянет orchestrator, а он — этот модуль
        key = _key()
        pipe = redis.pipeline()
        pipe.hincrby(key, f"{kind}:{'ok' if ok else 'bad'}", 1)
        pipe.expire(key, TTL)
        await pipe.execute()
    except Exception as e:
        log.debug(f"счётчик {kind}: {e!r}")


async def today(redis) -> dict[str, dict[str, int]]:
    """{вид: {"ok": n, "bad": n}} за сегодня (UTC)."""
    out: dict[str, dict[str, int]] = {}
    for field, n in (await redis.hgetall(_key())).items():
        kind, _, res = field.rpartition(":")
        out.setdefault(kind, {"ok": 0, "bad": 0})[res] = int(n)
    return out


def warnings(stats: dict[str, dict[str, int]]) -> list[str]:
    out = []
    for kind, s in sorted(stats.items()):
        bad, total = s.get("bad", 0), s.get("ok", 0) + s.get("bad", 0)
        if bad >= WARN_MIN and bad / total >= WARN_SHARE:
            out.append(f"{kind}: не разобрали {bad} из {total} за сегодня — проверить, не поменялась ли страница")
    return out
