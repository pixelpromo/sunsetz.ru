from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Location, NotificationSetting, User


async def get_or_create_user(session: AsyncSession, telegram_id: int, language: str) -> User:
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    if user is None:
        user = User(telegram_id=telegram_id, language=language, language_source="telegram")
        session.add(user)
        await session.flush()
        for event_type in ("sunrise", "sunset"):
            session.add(NotificationSetting(user_id=user.id, event_type=event_type, enabled=True, offset_minutes=30))
        await session.flush()
    elif user.language_source != "manual":
        user.language = language
    return user


async def set_primary_location(
    session: AsyncSession, user: User, *, name: str, latitude: float,
    longitude: float, timezone: str, source: str, country_code: str | None = None,
) -> Location:
    current = await session.scalar(select(Location).where(
        Location.user_id == user.id, Location.is_primary.is_(True)
    ))
    if current is not None:
        from app.database.models import NotificationJob
        await session.execute(
            update(NotificationJob)
            .where(
                NotificationJob.user_id == user.id,
                NotificationJob.status == "pending",
            )
            .values(status="cancelled")
        )
    if current is None:
        current = Location(user_id=user.id, name=name, latitude=latitude, longitude=longitude,
                           timezone=timezone, source=source, country_code=country_code, is_primary=True)
        session.add(current)
    else:
        current.name, current.latitude, current.longitude = name, latitude, longitude
        current.timezone, current.source, current.country_code = timezone, source, country_code
    await session.flush()
    return current
