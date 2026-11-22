from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select

from app.database.session import SessionFactory
from app.database.models import Location
from app.services.location_service import timezone_for_coordinates
from app.services.user_service import get_or_create_user, set_primary_location
from app.localization.catalog import normalize_language
from app.keyboards.main_menu import main_menu

router = Router(name="location")


@router.message(F.location)
async def receive_gps(message: Message) -> None:
    if not message.from_user or not message.location:
        return
    lang = normalize_language(message.from_user.language_code)
    latitude, longitude = message.location.latitude, message.location.longitude
    try:
        timezone = timezone_for_coordinates(latitude, longitude)
    except ValueError:
        await message.answer("Не удалось определить часовой пояс. Попробуй другое место.")
        return
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(session, message.from_user.id, lang)
            name = f"{latitude:.4f}, {longitude:.4f}"
            await set_primary_location(session, user, name=name, latitude=latitude,
                                       longitude=longitude, timezone=timezone, source="gps")
    await message.answer(f"Место сохранено: <b>{name}</b>\nЧасовой пояс: {timezone}", reply_markup=main_menu(lang))


@router.message(F.text.in_({"Ввести город", "Enter city"}))
async def ask_city(message: Message) -> None:
    await message.answer("Поиск по справочнику городов подключим следующим шагом. Пока можно отправить геолокацию кнопкой ниже.")
