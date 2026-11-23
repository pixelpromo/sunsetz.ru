"""Timer-triggered reminder planning and delivery using YDB."""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError

from app.config.settings import get_settings
from app.database.repository import (
    claim_due_jobs, finish_reminder_job, set_user_inactive,
)
from app.scheduler.planner import plan_upcoming_notifications
from app.telegram_proxy import PixelplusTelegramSession

logger = logging.getLogger(__name__)


def reminder_text(language: str, event_type: str, event_time: str, place: str) -> str:
    templates = {
        "ru": {"sunrise": "🌅 Скоро рассвет в {place}! Солнце взойдёт в {time}.",
              "sunset": "🌇 Не пропусти прекрасный закат в {place}! Он будет в {time}."},
        "en": {"sunrise": "🌅 Sunrise in {place} is coming up at {time}.",
              "sunset": "🌇 Don't miss the sunset in {place} at {time}!"},
        "es": {"sunrise": "🌅 El sol saldrá en {place} a las {time}.",
              "sunset": "🌇 ¡No te pierdas la puesta de sol en {place} a las {time}!"},
        "de": {"sunrise": "🌅 Sonnenaufgang in {place} ist um {time}.",
              "sunset": "🌇 Verpasse den Sonnenuntergang in {place} um {time} nicht!"},
        "fr": {"sunrise": "🌅 Le soleil se lèvera à {place} à {time}.",
              "sunset": "🌇 Ne manquez pas le coucher du soleil à {place} à {time} !"},
        "pt": {"sunrise": "🌅 O sol nasce em {place} às {time}.",
              "sunset": "🌇 Não percas o pôr do sol em {place} às {time}!"},
        "it": {"sunrise": "🌅 Il sole sorgerà a {place} alle {time}.",
              "sunset": "🌇 Non perdere il tramonto a {place} alle {time}!"},
        "tr": {"sunrise": "🌅 {place} için gün doğumu saati {time}.",
              "sunset": "🌇 {place} konumunda saat {time} gün batımını kaçırma!"},
        "zh": {"sunrise": "🌅 {place} 日出时间为 {time}。",
              "sunset": "🌇 别错过 {place} {time} 的日落！"},
        "ja": {"sunrise": "🌅 {place}の日の出は{time}です。",
              "sunset": "🌇 {place}の日の入りは{time}です。"},
    }
    return templates.get(language, templates["ru"])[event_type].format(
        place=place, time=event_time
    )


async def dispatch_due_jobs(bot: Bot, *, limit: int = 25) -> int:
    """Claim and deliver one bounded batch.

    Telegram send + YDB commit cannot be atomic: a crash after Telegram accepts
    a message but before the sent status is stored can cause one duplicate on
    lock expiry. Retries are bounded to five attempts.
    """
    jobs = await claim_due_jobs(limit=limit, lock_token=uuid.uuid4().hex)
    sent = 0
    for job in jobs:
        now = datetime.now(timezone.utc)
        if job.event_at <= now:
            await finish_reminder_job(job.job_id, status="cancelled", attempts=job.attempts)
            continue
        event_time = job.event_at.astimezone(ZoneInfo(job.timezone)).strftime("%H:%M")
        message = reminder_text(job.language, job.event_type, event_time, job.location_name)
        try:
            await bot.send_message(job.telegram_id, message)
        except TelegramForbiddenError:
            await set_user_inactive(job.telegram_id)
            await finish_reminder_job(
                job.job_id, status="failed", attempts=job.attempts,
                last_error="Bot blocked by user",
            )
        except TelegramAPIError as exc:
            attempts = job.attempts + 1
            if attempts >= 5:
                await finish_reminder_job(
                    job.job_id, status="failed", attempts=attempts,
                    last_error=str(exc)[:1000],
                )
            else:
                retry_at = datetime.now(timezone.utc) + timedelta(
                    minutes=min(60, 2 ** attempts)
                )
                await finish_reminder_job(
                    job.job_id, status="pending", attempts=attempts,
                    last_error=str(exc)[:1000], scheduled_at=retry_at,
                )
        except Exception as exc:
            attempts = job.attempts + 1
            retry_at = datetime.now(timezone.utc) + timedelta(minutes=min(60, 2 ** attempts))
            await finish_reminder_job(
                job.job_id, status="pending" if attempts < 5 else "failed",
                attempts=attempts, last_error=str(exc)[:1000],
                scheduled_at=retry_at,
            )
            logger.exception("Unexpected reminder delivery error for job %s", job.job_id)
        else:
            await finish_reminder_job(
                job.job_id, status="sent", attempts=job.attempts,
                sent_at=datetime.now(timezone.utc),
            )
            sent += 1
    return sent


async def poll_telegram_updates(bot: Bot, *, limit: int = 100, max_batches: int = 5) -> int:
    """Fetch pending updates through the Pixelplus gateway and dispatch them.

    The minute-triggered function cannot provide instant polling, but it can
    process queued messages without requiring an always-on paid VM.
    """
    from aiogram import Dispatcher
    from app.handlers.location import router as location_router
    from app.handlers.menu import router as menu_router
    from app.handlers.notifications import router as notifications_router
    from app.handlers.settings import router as settings_router
    from app.handlers.start import router as start_router

    dispatcher = Dispatcher()
    for router in (
        start_router, menu_router, notifications_router,
        settings_router, location_router,
    ):
        dispatcher.include_router(router)

    processed = 0
    offset: int | None = None
    for _ in range(max_batches):
        updates = await bot.get_updates(
            offset=offset, limit=limit, timeout=0,
            allowed_updates=("message", "callback_query", "edited_message"),
        )
        if not updates:
            break
        for update in updates:
            await dispatcher.feed_update(bot, update)
            processed += 1
            offset = update.update_id + 1
    return processed

async def _timer_handler_async() -> dict:
    """Poll queued Telegram updates and deliver due reminders in one free timer run."""
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    if not settings.tg_proxy_key:
        raise RuntimeError(
            "TG_PROXY_KEY is required: reminder messages must use tg.pixelplus.ru"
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
    try:
        received = await poll_telegram_updates(bot)
        planned = await plan_upcoming_notifications()
        delivered = await dispatch_due_jobs(bot, limit=25)
    finally:
        await bot.session.close()

    logger.info(
        "Timer invocation received=%s planned=%s delivered=%s",
        received, planned, delivered,
    )
    return {
        "statusCode": 200,
        "body": f"received={received}; planned={planned}; delivered={delivered}",
    }


def timer_handler(event: dict, context) -> dict:
    """Synchronous Yandex Cloud Timer trigger entry point."""
    del event, context
    return asyncio.run(_timer_handler_async())


async def main() -> None:
    """Legacy local polling worker retained for development only."""
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        while True:
            try:
                await plan_upcoming_notifications()
                await dispatch_due_jobs(bot)
            except Exception:
                logger.exception("Reminder timer cycle failed")
            await asyncio.sleep(60)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
