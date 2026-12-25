import asyncio
import logging
import signal
from telegram.ext import Application, CommandHandler
from bot.handlers import cmd_start
from bot.watch_buttons import handler as watch_buttons, lot_handler as lot_buttons
from bot.vault_buttons import handler as vault_buttons
from bot.daily_report import daily_loop, make_stats_command
from config.settings import settings
from logsetup import setup_logging

log = logging.getLogger("bot")


async def run():
    setup_logging()
    app = Application.builder().token(settings.BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    # кнопки под сообщениями слежек (пауза / стоп / включить) — bot/watch_buttons.py
    app.add_handler(watch_buttons)
    app.add_handler(vault_buttons)        # «да / нет» под крупным выводом и заявкой Bot Buy
    app.add_handler(lot_buttons)          # «🔴 TARGET» / «Не интересно» под лотом (14.12)

    # сводка посетителей владельцу: раз в день + по /stats (только при ADMIN_CHAT_ID)
    # (статистика — в data/stats.db, папка data подключена и к боту: docker-compose.yml)
    report_task = None
    if settings.ADMIN_CHAT_ID:
        app.add_handler(CommandHandler("stats", make_stats_command(settings.ADMIN_CHAT_ID)))

    log.info("Bot started.")
    await app.initialize()
    await app.updater.start_polling()
    await app.start()
    if settings.ADMIN_CHAT_ID:
        report_task = asyncio.create_task(
            daily_loop(app.bot, settings.ADMIN_CHAT_ID, settings.REPORT_HOUR))
        log.info(f"Daily report on, {settings.REPORT_HOUR}:00 Kyiv")

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGINT, stop_event.set)
    loop.add_signal_handler(signal.SIGTERM, stop_event.set)

    await stop_event.wait()

    log.info("Stopping...")
    if report_task:
        report_task.cancel()
    await app.updater.stop()
    await app.stop()
    await app.shutdown()


if __name__ == "__main__":
    asyncio.run(run())
