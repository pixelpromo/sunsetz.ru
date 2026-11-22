from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import or_, select

from app.database.models import City
from app.database.session import SessionFactory
from app.localization.catalog import normalize_language
from app.keyboards.location import CITY_LABELS
from app.keyboards.main_menu import LABELS
from app.keyboards.main_menu import main_menu
from app.services.location_service import timezone_for_coordinates
from app.services.user_service import get_or_create_user, set_primary_location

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
            await set_primary_location(
                session, user, name=name, latitude=latitude, longitude=longitude,
                timezone=timezone, source="gps",
            )
    await message.answer(
        f"Место сохранено: <b>{name}</b>\nЧасовой пояс: {timezone}",
        reply_markup=main_menu(lang),
    )


CITY_BUTTONS = {labels[0] for labels in CITY_LABELS.values()}\nMENU_BUTTONS = {label for labels in LABELS.values() for label in labels}\n\n\n@router.message(F.text.in_(CITY_BUTTONS))
async def ask_city(message: Message) -> None:
    await message.answer("Напиши название города. Например: Хоста или Tallinn.")


@router.message(F.text)
async def search_city(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    if message.text.startswith("/") or message.text in {
        "📍 Место", "📍 Location", "🌅 Сегодня", "🌇 Завтра",
        "🌅 Today", "🌇 Tomorrow", "🔔 Уведомления", "🔔 Reminders",
        "⚙️ Настройки", "⚙️ Settings", "Ввести город", "Enter city",
        "Отмена", "Cancel",
    }:
        return
    term = message.text.strip()
    if len(term) < 2:
        await message.answer("Введи хотя бы 2 символа.")
        return
    async with SessionFactory() as session:
        cities = (await session.scalars(
            select(City).where(
                or_(
                    City.name.ilike(f"%{term}%"),
                    City.ascii_name.ilike(f"%{term}%"),
                    City.alternate_names.ilike(f"%{term}%"),
                )
            ).limit(8)
        )).all()
    if not cities:
        await message.answer("Город не найден. Попробуй другое написание или отправь геолокацию.")
        return
    buttons = []
    for city in cities:
        label = f"{city.name}, {city.country_code}"
        if city.admin1:
            label += f" · {city.admin1}"
        buttons.append([
            InlineKeyboardButton(text=label[:64], callback_data=f"city:{city.geoname_id}")
        ])
    await message.answer(
        "Выбери подходящее место:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("city:"))
async def select_city(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        return
    geoname_id = int(callback.data.split(":", maxsplit=1)[1])
    async with SessionFactory() as session:
        async with session.begin():
            city = await session.get(City, geoname_id)
            if city is None:
                await callback.answer("Город больше недоступен.", show_alert=True)
                return
            user = await get_or_create_user(
                session, callback.from_user.id,
                normalize_language(callback.from_user.language_code),
            )
            await set_primary_location(
                session, user, name=city.name, latitude=city.latitude,
                longitude=city.longitude, timezone=city.timezone,
                source="geonames", country_code=city.country_code,
            )
            label = f"{city.name}, {city.country_code}"
            timezone = city.timezone
    await callback.answer("Место сохранено")
    if callback.message:
        await callback.message.answer(
            f"📍 <b>{label}</b>\nЧасовой пояс: {timezone}",
            reply_markup=main_menu(normalize_language(callback.from_user.language_code)),
        )
