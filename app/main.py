"""Local long-polling entry point.

The same YDB-backed handlers are used locally and in Cloud Functions. Configure
BOT_TOKEN, YDB_ENDPOINT, YDB_DATABASE, and YDB service-account credentials.
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.config.settings import get_settings
from app.handlers.location import router as location_router
from app.handlers.menu import router as menu_router
from app.handlers.notifications import router as notifications_router
from app.handlers.settings import router as settings_router
from app.handlers.start import router as start_router


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    for router in (
        start_router, menu_router, notifications_router, settings_router, location_router
    ):
        dispatcher.include_router(router)

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
