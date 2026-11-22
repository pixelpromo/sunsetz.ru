from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from app.database.repository import get_or_create_user
from app.keyboards.main_menu import main_menu
from app.localization.catalog import normalize_language, translate

router = Router(name="start")


@router.message(CommandStart())
async def command_start(message: Message) -> None:
    if not message.from_user:
        return
    user = await get_or_create_user(
        message.from_user.id, normalize_language(message.from_user.language_code)
    )
    await message.answer(
        translate(user.language, "welcome"), reply_markup=main_menu(user.language)
    )
