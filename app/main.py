"""Always-on Telegram long-polling process.

Run this process on an always-on VM/container. All Telegram Bot API calls,
including getUpdates and replies, go through tg.pixelplus.ru.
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
from app.telegram_proxy import PixelplusTelegramSession


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)

    if not settings.tg_proxy_key:
        raise RuntimeError(
            "TG_PROXY_KEY is required: all Telegram API traffic must use tg.pixelplus.ru"
        )

    session = PixelplusTelegramSession(
        settings.tg_proxy_key.get_secret_value(),
        timeout=35,
    )
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    for router in (
        start_router,
        menu_router,
        notifications_router,
        settings_router,
        location_router,
    ):
        dispatcher.include_router(router)

    try:
        me = await bot.get_me()
        logging.getLogger(__name__).info(
            "Starting continuous Pixelplus polling as @%s", me.username
        )
        await dispatcher.start_polling(
            bot,
            polling_timeout=20,
            handle_signals=True,
            close_bot_session=False,
        )
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
