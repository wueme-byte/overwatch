"""Слежка в своём процессе — контейнер watcher (шаг 8 чек-листа уведомлений, 12.12.2026).

Зачем: внутри API слежка делила с сайтом одно ядро и один цикл событий — тяжёлый проход
(десятки коллекций, разбор лотов) тормозил ответы людям, а сбой слежки мог уронить API.
Теперь API и слежка падают и перезапускаются независимо.

Что общее с API: Redis (лоты коллекций, скрытые лоты, счётчик лимита GetGems — net.use_shared)
и SQLite со слежками (/data/watches.db, режим WAL). Загрузку коллекций и маркет Telegram
делает API по просьбе отсюда (apilink.py).

Запуск: python -m watch_main (docker-compose.yml, сервис watcher). Включается вместе с
WATCHER_SEPARATE=1 в .env — тогда API свою копию слежки не запускает. Убрать переменную и
остановить watcher — слежка снова внутри API.
"""
import asyncio
import logging
import signal

import apilink
import net
from common import orchestrator, redis
from config.settings import settings
from logsetup import setup_logging
from watcher import watch_loop

log = logging.getLogger("Watch")
# Разобранных копий в памяти: больше, чем мест для слежек у владельца (10). Было 6 при 7 коллекциях —
# они вытесняли друг друга, и копию распаковывали заново (25.12.2026)
MEM_COLLECTIONS = 12


async def main() -> None:
    apilink.remote = True
    orchestrator.load_elsewhere = apilink.load_collection
    orchestrator.mem_max = MEM_COLLECTIONS
    net.use_shared(redis)
    task = asyncio.current_task()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)   # docker stop
    try:
        if not settings.WATCHER_SEPARATE:
            # слежку крутит API; вторая копия слала бы каждое уведомление дважды — просто ждём
            log.warning("WATCHER_SEPARATE не задан — слежка работает внутри API, здесь простой")
            await asyncio.Event().wait()
        log.info("слежка запущена отдельным процессом")
        await watch_loop()
    except asyncio.CancelledError:
        log.info("слежка остановлена")
    finally:
        await net.close()
        await redis.aclose()


if __name__ == "__main__":
    setup_logging()
    asyncio.run(main())
