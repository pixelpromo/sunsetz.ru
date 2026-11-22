from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from app.database.models import User
from app.database.session import SessionFactory
from app.keyboards.main_menu import LABELS, main_menu
from app.localization.catalog import normalize_language
from app.services.user_service import get_or_create_user

router = Router(name="settings")
LANGUAGE_NAMES = {
    "ru": "Русский", "en": "English", "es": "Español", "de": "Deutsch",
    "fr": "Français", "pt": "Português", "it": "Italiano", "tr": "Türkçe",
    "zh": "简体中文", "ja": "日本語",
}
SETTINGS_BUTTONS = {labels[4] for labels in LABELS.values()}


def language_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=name, callback_data=f"language:{code}")
        for code, name in LANGUAGE_NAMES.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons[i:i + 2] for i in range(0, len(buttons), 2)])


@router.message(F.text.in_(SETTINGS_BUTTONS))
async def settings_menu(message: Message) -> None:
    await message.answer(
        "Выбери язык интерфейса:" if normalize_language(
            message.from_user.language_code if message.from_user else None
        ) == "ru" else "Choose your interface language:",
        reply_markup=language_keyboard(),
    )


@router.callback_query(F.data.startswith("language:"))
async def set_language(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return
    language = callback.data.split(":", maxsplit=1)[1]
    if language not in LANGUAGE_NAMES:
        await callback.answer("Unknown language", show_alert=True)
        return
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(
                session, callback.from_user.id,
                normalize_language(callback.from_user.language_code),
            )
            user.language = language
            user.language_source = "manual"
    await callback.answer("Language saved")
    await callback.bot.send_message(
        callback.from_user.id,
        f"Language: {LANGUAGE_NAMES[language]}",
        reply_markup=main_menu(language),
    )
