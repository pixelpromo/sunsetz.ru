from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.database.models import Location, NotificationJob, NotificationSetting, User
from app.database.session import SessionFactory
from app.services.sun_service import calculate_sun_events


async def plan_upcoming_notifications() -> int:
    """Create reminder jobs for today and tomorrow; safe to run repeatedly."""
    created = 0
    async with SessionFactory() as session:
        rows = (await session.execute(
            select(Location, User).join(User, User.id == Location.user_id)
            .where(Location.is_primary.is_(True), User.is_active.is_(True))
        )).all()

        for location, user in rows:
            settings = (await session.scalars(
                select(NotificationSetting).where(NotificationSetting.user_id == user.id)
            )).all()
            enabled = {item.event_type: item for item in settings if item.enabled}
            if not enabled:
                continue

            local_now = datetime.now(ZoneInfo(location.timezone))
            for day_offset in (0, 1):
                event_date = local_now.date() + timedelta(days=day_offset)
                events = calculate_sun_events(
                    location.latitude, location.longitude, event_date, location.timezone
                )
                for event_type, event_at in (
                    ("sunrise", events.sunrise), ("sunset", events.sunset)
                ):
                    preference = enabled.get(event_type)
                    if preference is None or event_at is None:
                        continue
                    scheduled_at = event_at - timedelta(minutes=preference.offset_minutes)
                    if scheduled_at <= local_now:
                        continue
                    existing = await session.scalar(select(NotificationJob).where(
                        NotificationJob.user_id == user.id,
                        NotificationJob.location_id == location.id,
                        NotificationJob.event_type == event_type,
                        NotificationJob.event_at == event_at,
                    ))
                    if existing is None:
                        session.add(NotificationJob(
                            user_id=user.id, location_id=location.id,
                            event_type=event_type, event_at=event_at,
                            scheduled_at=scheduled_at, status="pending",
                        ))
                        created += 1
                    elif existing.status in {"cancelled", "pending"}:
                        existing.scheduled_at = scheduled_at
                        existing.status = "pending"
                        existing.attempts = 0
        await session.commit()
    return created
