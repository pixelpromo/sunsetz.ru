from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.database.repository import (
    CityRecord, cache_city, get_city, get_or_create_user, set_location,
)
from app.localization.catalog import normalize_language
from app.keyboards.location import CITY_LABELS
from app.keyboards.main_menu import main_menu
from app.services.geocoding_service import search_cities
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
        "Введи город командой /city название. Например: /city Tallinn."
    )


@router.message(Command("city"))
async def search_city(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or len(parts[1].strip()) < 2:
        await message.answer("Укажи город: /city Tallinn")
        return
    term = parts[1].strip()
    if len(term) < 2:
        await message.answer("Введи хотя бы 2 символа.")
        return
    try:
        cities = await search_cities(term)
    except Exception:
        await message.answer(
            "Не удалось выполнить поиск города. Попробуй позже или отправь геолокацию."
        )
        return
    if not cities:
        await message.answer("Город не найден. Попробуй другое написание или отправь геолокацию.")
        return
    buttons = []
    for city in cities:
        await cache_city(CityRecord(
            geoname_id=city.geoname_id, name=city.name,
            country_code=city.country_code, admin1=city.admin1,
            latitude=city.latitude, longitude=city.longitude, timezone=city.timezone,
        ))
        label = f"{city.name}, {city.country_code}"
        if city.admin1:
            label += f" · {city.admin1}"
        buttons.append([
            InlineKeyboardButton(
                text=label[:64], callback_data=f"city:{city.geoname_id}"
            )
        ])
    await message.answer(
        "Выбери подходящее место:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("city:"))
async def select_city(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return
    try:
        geoname_id = int(callback.data.split(":", maxsplit=1)[1])
    except ValueError:
        await callback.answer("Некорректный город.", show_alert=True)
        return
    city = await get_city(geoname_id)
    if city is None:
        await callback.answer("Город больше недоступен. Найди его ещё раз.", show_alert=True)
        return
    user = await get_or_create_user(
        callback.from_user.id, normalize_language(callback.from_user.language_code)
    )
    await set_location(
        callback.from_user.id, name=city.name, latitude=city.latitude,
        longitude=city.longitude, timezone_name=city.timezone,
        source="geocoding", country_code=city.country_code,
    )
    label = f"{city.name}, {city.country_code}"
    await callback.answer("Место сохранено")
    if callback.message:
        await callback.bot.send_message(
            callback.from_user.id,
            f"📍 <b>{label}</b>\nЧасовой пояс: {city.timezone}",
            reply_markup=main_menu(user.language),
        )
