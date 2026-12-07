import asyncio
import logging
import signal
from telegram.ext import Application, CommandHandler
from redis.asyncio import from_url
from bot.handlers import cmd_start
from bot.daily_report import daily_loop, make_stats_command
from config.settings import settings
from logsetup import setup_logging

log = logging.getLogger("bot")


async def run():
    setup_logging()
    app = Application.builder().token(settings.BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))

    # сводка посетителей владельцу: раз в день + по /stats (только при ADMIN_CHAT_ID)
    redis = report_task = None
    if settings.ADMIN_CHAT_ID:
        redis = from_url(settings.REDIS_URL, decode_responses=True)
        app.add_handler(CommandHandler("stats", make_stats_command(redis, settings.ADMIN_CHAT_ID)))

    log.info("Bot started.")
    await app.initialize()
    await app.updater.start_polling()
    await app.start()
    if redis:
        report_task = asyncio.create_task(
            daily_loop(app.bot, redis, settings.ADMIN_CHAT_ID, settings.REPORT_HOUR))
        log.info(f"Daily report on, {settings.REPORT_HOUR}:00 Kyiv")

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGINT, stop_event.set)
    loop.add_signal_handler(signal.SIGTERM, stop_event.set)

    await stop_event.wait()

    log.info("Stopping...")
    if report_task:
        report_task.cancel()
    if redis:
        await redis.aclose()
    await app.updater.stop()
    await app.stop()
    await app.shutdown()


if __name__ == "__main__":
    asyncio.run(run())
