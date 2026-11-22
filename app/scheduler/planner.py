"""Bounded, repeatable reminder planning for timer-triggered invocations."""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.database.repository import (
    list_active_reminder_users, upsert_reminder_job,
)
from app.services.sun_service import calculate_sun_events

logger = logging.getLogger(__name__)


async def plan_upcoming_notifications() -> int:
    """Plan reminders for today and tomorrow; deterministic IDs make retries safe."""
    created = 0
    users = await list_active_reminder_users()
    for user in users:
        enabled = {item.event_type: item for item in user.settings if item.enabled}
        if not enabled:
            continue
        local_now = datetime.now(ZoneInfo(user.timezone))
        for day_offset in (0, 1):
            event_date = local_now.date() + timedelta(days=day_offset)
            events = calculate_sun_events(
                user.latitude, user.longitude, event_date, user.timezone
            )
            for event_type, event_at in (
                ("sunrise", events.sunrise), ("sunset", events.sunset)
            ):
                preference = enabled.get(event_type)
                if preference is None or event_at is None or event_at <= local_now:
                    continue
                scheduled_at = event_at - timedelta(minutes=preference.offset_minutes)
                # Stable key prevents duplicate rows on repeated timer invocations.
                key = f"{user.telegram_id}:{event_type}:{event_at.isoformat()}"
                job_id = hashlib.sha256(key.encode()).hexdigest()
                await upsert_reminder_job(
                    job_id=job_id, telegram_id=user.telegram_id,
                    event_type=event_type, event_at=event_at.astimezone(timezone.utc),
                    scheduled_at=scheduled_at.astimezone(timezone.utc),
                    location_name=user.location_name, timezone_name=user.timezone,
                )
                created += 1
    logger.info("Planned or refreshed %s reminder jobs", created)
    return created
