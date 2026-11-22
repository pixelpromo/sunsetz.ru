from aiogram import F, Router
from aiogram.types import Message

router = Router(name="settings")


@router.message(F.text.in_({"⚙️ Настройки", "⚙️ Settings"}))
async def settings_menu(message: Message) -> None:
    await message.answer("Язык интерфейса определяется настройками Telegram. Ручной выбор языка добавим следующим этапом.")
