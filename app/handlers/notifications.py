from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.database.repository import (
    get_or_create_user, get_settings, update_setting,
)
from app.keyboards.main_menu import LABELS
from app.localization.catalog import normalize_language

router = Router(name="notifications")
OFFSETS = (5, 10, 15, 20, 30, 45, 60)
REMINDER_BUTTONS = {labels[3] for labels in LABELS.values()}


def reminder_keyboard(settings) -> InlineKeyboardMarkup:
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
    user = await get_or_create_user(telegram_id, language)
    settings = await get_settings(telegram_id)
    await message.answer(
        "Настрой напоминания о рассвете и закате:" if user.language == "ru"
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


@router.message(F.text.regexp(r"^/offset\\s+(sunrise|sunset)\\s+(\\d{1,3})$"))
async def set_custom_offset(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    _, event_type, offset_text = message.text.split()
    offset = int(offset_text)
    if not 1 <= offset <= 180:
        await message.answer("Интервал должен быть от 1 до 180 минут.")
        return
    await get_or_create_user(
        message.from_user.id, normalize_language(message.from_user.language_code)
    )
    try:
        await update_setting(message.from_user.id, event_type, offset_minutes=offset)
    except LookupError:
        await message.answer("Настройка не найдена.")
        return
    await message.answer(
        f"Интервал сохранён: {offset} мин." if
        normalize_language(message.from_user.language_code) == "ru"
        else f"Reminder interval saved: {offset} min."
    )


@router.callback_query(F.data.startswith("reminder:"))
async def update_reminder(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return
    parts = callback.data.split(":")
    if len(parts) not in (3, 4):
        await callback.answer("Invalid reminder action.", show_alert=True)
        return
    action, event_type = parts[1], parts[2]
    if event_type not in {"sunrise", "sunset"}:
        await callback.answer("Unknown event.", show_alert=True)
        return
    await get_or_create_user(
        callback.from_user.id, normalize_language(callback.from_user.language_code)
    )
    try:
        if action == "toggle":
            current = next(
                item for item in await get_settings(callback.from_user.id)
                if item.event_type == event_type
            )
            await update_setting(
                callback.from_user.id, event_type, enabled=not current.enabled
            )
        elif action == "offset" and len(parts) == 4:
            offset = int(parts[3])
            if not 1 <= offset <= 180:
                raise ValueError
            await update_setting(
                callback.from_user.id, event_type, offset_minutes=offset
            )
        else:
            raise ValueError
    except (ValueError, LookupError, StopIteration):
        await callback.answer("Invalid reminder setting.", show_alert=True)
        return
    await callback.answer("Saved")
    if callback.message:
        await callback.bot.send_message(
            callback.message.chat.id, "Настройки сохранены."
        )
