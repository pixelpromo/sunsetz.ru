from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from app.database.session import SessionFactory
from app.keyboards.main_menu import main_menu
from app.localization.catalog import normalize_language, translate
from app.services.user_service import get_or_create_user

router = Router(name="start")


@router.message(CommandStart())
async def command_start(message: Message) -> None:
    if not message.from_user:
        return
    language = normalize_language(message.from_user.language_code)
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(session, message.from_user.id, language)
            language = user.language
    await message.answer(translate(language, "welcome"), reply_markup=main_menu(language))
