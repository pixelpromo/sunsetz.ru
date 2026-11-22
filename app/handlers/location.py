from aiogram import F, Router
from aiogram.types import Message

from app.database.repository import get_or_create_user, set_location
from app.localization.catalog import normalize_language
from app.keyboards.location import CITY_LABELS
from app.keyboards.main_menu import main_menu
from app.services.location_service import timezone_for_coordinates

router = Router(name="location")


@router.message(F.location)
async def receive_gps(message: Message) -> None:
    if not message.from_user or not message.location:
        return
    language = normalize_language(message.from_user.language_code)
    latitude, longitude = message.location.latitude, message.location.longitude
    try:
        timezone_name = timezone_for_coordinates(latitude, longitude)
    except ValueError:
        await message.answer("Не удалось определить часовой пояс. Попробуй другое место.")
        return
    user = await get_or_create_user(message.from_user.id, language)
    name = f"{latitude:.4f}, {longitude:.4f}"
    await set_location(
        message.from_user.id, name=name, latitude=latitude, longitude=longitude,
        timezone_name=timezone_name, source="gps",
    )
    await message.answer(
        f"Место сохранено: <b>{name}</b>\nЧасовой пояс: {timezone_name}",
        reply_markup=main_menu(user.language),
    )


CITY_BUTTONS = {labels[0] for labels in CITY_LABELS.values()}


@router.message(F.text.in_(CITY_BUTTONS))
async def ask_city(message: Message) -> None:
    await message.answer(
        "Поиск города по названию временно недоступен после переноса на YDB. "
        "Отправь геолокацию через кнопку ниже."
    )
