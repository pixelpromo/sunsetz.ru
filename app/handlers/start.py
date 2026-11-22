from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from app.localization.catalog import normalize_language, translate

router = Router(name="start")


@router.message(CommandStart())
async def command_start(message: Message) -> None:
    language = normalize_language(message.from_user.language_code if message.from_user else None)
    await message.answer(translate(language, "welcome"))
