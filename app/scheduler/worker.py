"""Database-backed reminder planner and dispatcher."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from sqlalchemy import or_, select

from app.config.settings import get_settings
from app.database.models import Location, NotificationJob, User
from app.database.session import SessionFactory, init_database
from app.scheduler.planner import plan_upcoming_notifications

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


async def dispatch_due_jobs(bot: Bot) -> int:
    now = datetime.now(timezone.utc)
    stale_lock = now - timedelta(minutes=5)
    async with SessionFactory() as session:
        async with session.begin():
            jobs = (await session.scalars(
                select(NotificationJob)
                .where(
                    NotificationJob.scheduled_at <= now,
                    or_(
                        NotificationJob.status == "pending",
                        (NotificationJob.status == "processing")
                        & (NotificationJob.locked_at < stale_lock),
                    ),
                )
                .order_by(NotificationJob.scheduled_at)
                .limit(25)
                .with_for_update(skip_locked=True)
            )).all()
            job_ids = [job.id for job in jobs]
            for job in jobs:
                job.status = "processing"
                job.locked_at = now

    sent = 0
    for job_id in job_ids:
        async with SessionFactory() as session:
            job = await session.get(NotificationJob, job_id)
            if job is None:
                continue
            user = await session.get(User, job.user_id)
            if user is None or not user.is_active or job.event_at <= now:
                job.status = "cancelled"
                await session.commit()
                continue
            location = await session.get(Location, job.location_id)
            if location is None:
                job.status = "cancelled"
                await session.commit()
                continue
            event_time = job.event_at.astimezone(ZoneInfo(location.timezone)).strftime("%H:%M")
            text = reminder_text(user.language, job.event_type, event_time, location.name)
            try:
                await bot.send_message(user.telegram_id, text)
                job.status = "sent"
                job.sent_at = datetime.now(timezone.utc)
                job.locked_at = None
                sent += 1
            except TelegramForbiddenError:
                user.is_active = False
                job.status = "failed"
                job.last_error = "Bot blocked by user"
                job.locked_at = None
            except TelegramAPIError as exc:
                job.attempts += 1
                job.last_error = str(exc)[:1000]
                job.locked_at = None
                if job.attempts >= 5:
                    job.status = "failed"
                else:
                    job.status = "pending"
                    job.scheduled_at = datetime.now(timezone.utc) + timedelta(
                        minutes=min(60, 2 ** job.attempts)
                    )
            await session.commit()
    return sent


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    await init_database()
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    last_plan = datetime.min.replace(tzinfo=timezone.utc)
    try:
        while True:
            now = datetime.now(timezone.utc)
            if now - last_plan >= timedelta(minutes=10):
                try:
                    count = await plan_upcoming_notifications()
                    logger.info("Planned %s notification jobs", count)
                    last_plan = now
                except Exception:
                    logger.exception("Notification planning failed")
            try:
                count = await dispatch_due_jobs(bot)
                if count:
                    logger.info("Sent %s notifications", count)
            except Exception:
                logger.exception("Notification dispatch failed")
            await asyncio.sleep(5)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
