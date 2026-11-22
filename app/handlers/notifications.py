from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from app.database.models import NotificationJob, NotificationSetting
from app.database.session import SessionFactory
from app.keyboards.main_menu import LABELS
from app.localization.catalog import normalize_language
from app.services.user_service import get_or_create_user

router = Router(name="notifications")
OFFSETS = (5, 10, 15, 20, 30, 45, 60)
REMINDER_BUTTONS = {labels[3] for labels in LABELS.values()}


def reminder_keyboard(settings: list[NotificationSetting]) -> InlineKeyboardMarkup:
    by_type = {item.event_type: item for item in settings}
    rows = []
    for event_type, label in (("sunrise", "🌅 Sunrise"), ("sunset", "🌇 Sunset")):
        item = by_type.get(event_type)
        if item is None:
            continue
        state = "ON" if item.enabled else "OFF"
        rows.append([InlineKeyboardButton(
            text=f"{label}: {state} · {item.offset_minutes} min",
            callback_data=f"reminder:toggle:{event_type}",
        )])
        rows.append([
            InlineKeyboardButton(
                text=f"{offset} min",
                callback_data=f"reminder:offset:{event_type}:{offset}",
            )
            for offset in OFFSETS
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_settings(message: Message, telegram_id: int, language: str) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(session, telegram_id, language)
            language = user.language
            settings = (await session.scalars(
                select(NotificationSetting).where(NotificationSetting.user_id == user.id)
            )).all()
    await message.answer(
        "Настрой напоминания о рассвете и закате:" if language == "ru"
        else "Configure sunrise and sunset reminders:",
        reply_markup=reminder_keyboard(settings),
    )


@router.message(F.text.in_(REMINDER_BUTTONS))
async def show_reminders(message: Message) -> None:
    if message.from_user:
        await render_settings(
            message, message.from_user.id,
            normalize_language(message.from_user.language_code),
        )


@router.message(F.text.regexp(r"^/offset\s+(sunrise|sunset)\s+(\d{1,3})$"))
async def set_custom_offset(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    parts = message.text.split()
    event_type, offset_text = parts[1], parts[2]
    offset = int(offset_text)
    if not 1 <= offset <= 180:
        await message.answer("Интервал должен быть от 1 до 180 минут.")
        return
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(
                session, message.from_user.id,
                normalize_language(message.from_user.language_code),
            )
            setting = await session.scalar(select(NotificationSetting).where(
                NotificationSetting.user_id == user.id,
                NotificationSetting.event_type == event_type,
            ))
            if setting is None:
                await message.answer("Настройка не найдена.")
                return
            setting.offset_minutes = offset
            await session.execute(
                NotificationJob.__table__.update()
                .where(
                    NotificationJob.user_id == user.id,
                    NotificationJob.event_type == event_type,
                    NotificationJob.status == "pending",
                )
                .values(status="cancelled")
            )
            language = user.language
    await message.answer(
        f"Интервал сохранён: {offset} мин." if language == "ru"
        else f"Reminder interval saved: {offset} min."
    )


@router.callback_query(F.data.startswith("reminder:"))
async def update_reminder(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return
    parts = callback.data.split(":")
    action, event_type = parts[1], parts[2]
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(
                session, callback.from_user.id,
                normalize_language(callback.from_user.language_code),
            )
            language = user.language
            setting = await session.scalar(select(NotificationSetting).where(
                NotificationSetting.user_id == user.id,
                NotificationSetting.event_type == event_type,
            ))
            if setting is None:
                await callback.answer("Setting not found.", show_alert=True)
                return
            if action == "toggle":
                setting.enabled = not setting.enabled
            elif action == "offset" and len(parts) == 4:
                offset = int(parts[3])
                if not 1 <= offset <= 180:
                    await callback.answer("Invalid reminder interval.", show_alert=True)
                    return
                setting.offset_minutes = offset
            await session.execute(
                NotificationJob.__table__.update()
                .where(
                    NotificationJob.user_id == user.id,
                    NotificationJob.event_type == event_type,
                    NotificationJob.status == "pending",
                )
                .values(status="cancelled")
            )
    await callback.answer("Saved")
    if callback.message:
        await callback.bot.send_message(
            callback.message.chat.id,
            "Настройки сохранены." if language == "ru" else "Reminder settings saved.",
        )
