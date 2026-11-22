from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select

from app.database.models import NotificationSetting
from app.database.session import SessionFactory
from app.localization.catalog import normalize_language
from app.services.user_service import get_or_create_user

router = Router(name="notifications")


@router.message(F.text.in_({"🔔 Уведомления", "🔔 Reminders"}))
async def show_reminders(message: Message) -> None:
    if not message.from_user:
        return
    lang = normalize_language(message.from_user.language_code)
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(session, message.from_user.id, lang)
            settings = (await session.scalars(
                select(NotificationSetting).where(NotificationSetting.user_id == user.id)
            )).all()
            lines = ["Настройки напоминаний:"]
            for item in settings:
                label = "Рассвет" if item.event_type == "sunrise" else "Закат"
                state = "включено" if item.enabled else "выключено"
                lines.append(f"{label}: {state}, за {item.offset_minutes} мин.")
    await message.answer("\n".join(lines))
