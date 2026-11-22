from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select

from app.database.models import Location
from app.database.session import SessionFactory
from app.keyboards.location import location_keyboard
from app.keyboards.main_menu import main_menu
from app.localization.catalog import normalize_language
from app.services.forecast_service import forecast_for_location
from app.services.user_service import get_or_create_user

router = Router(name="menu")


@router.message(F.text.in_({"📍 Место", "📍 Location"}))
async def choose_location(message: Message) -> None:
    lang = normalize_language(message.from_user.language_code if message.from_user else None)
    await message.answer(
        "Отправь геолокацию или введи название города."
        if lang == "ru" else "Share your location or enter a city name.",
        reply_markup=location_keyboard(lang),
    )


@router.message(F.text.in_({"🌅 Сегодня", "🌇 Завтра", "🌅 Today", "🌇 Tomorrow"}))
async def show_forecast(message: Message) -> None:
    if not message.from_user:
        return
    lang = normalize_language(message.from_user.language_code)
    async with SessionFactory() as session:
        async with session.begin():
            user = await get_or_create_user(session, message.from_user.id, lang)
            location = await session.scalar(
                select(Location).where(
                    Location.user_id == user.id, Location.is_primary.is_(True)
                )
            )
            if location is None:
                await message.answer(
                    "Сначала выбери место: нажми «📍 Место»."
                    if lang == "ru" else "Set your location first: tap Location.",
                    reply_markup=main_menu(lang),
                )
                return
            latitude, longitude, timezone, location_name = (
                location.latitude, location.longitude, location.timezone, location.name
            )
    tomorrow = message.text in {"🌇 Завтра", "🌇 Tomorrow"}
    days = forecast_for_location(latitude, longitude, timezone, 2)
    day, events = days[1 if tomorrow else 0]
    title = "Завтра" if tomorrow else "Сегодня"
    sunrise = events.sunrise.strftime("%H:%M") if events.sunrise else "—"
    sunset = events.sunset.strftime("%H:%M") if events.sunset else "—"
    await message.answer(
        f"📍 <b>{location_name}</b>\n{title}, {day:%d.%m.%Y}"
        f"\n🌅 Рассвет: <b>{sunrise}</b>\n🌇 Закат: <b>{sunset}</b>",
        reply_markup=main_menu(lang),
    )
