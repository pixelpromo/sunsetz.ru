from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.database.repository import get_or_create_user, set_language
from app.keyboards.main_menu import LABELS, main_menu
from app.localization.catalog import normalize_language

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
    return InlineKeyboardMarkup(
        inline_keyboard=[buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    )


@router.message(F.text.in_(SETTINGS_BUTTONS))
async def settings_menu(message: Message) -> None:
    await message.answer(
        "Выбери язык интерфейса:" if normalize_language(
            message.from_user.language_code if message.from_user else None
        ) == "ru" else "Choose your interface language:",
        reply_markup=language_keyboard(),
    )


@router.callback_query(F.data.startswith("language:"))
async def set_language_handler(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return
    language = callback.data.split(":", maxsplit=1)[1]
    if language not in LANGUAGE_NAMES:
        await callback.answer("Unknown language", show_alert=True)
        return
    await get_or_create_user(
        callback.from_user.id, normalize_language(callback.from_user.language_code)
    )
    await set_language(callback.from_user.id, language)
    await callback.answer("Language saved")
    await callback.bot.send_message(
        callback.from_user.id,
        f"Language: {LANGUAGE_NAMES[language]}",
        reply_markup=main_menu(language),
    )
