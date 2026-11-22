from aiogram import F, Router
from aiogram.types import Message

from app.database.repository import get_location, get_or_create_user
from app.keyboards.location import location_keyboard
from app.keyboards.main_menu import LABELS, main_menu
from app.localization.catalog import normalize_language
from app.services.forecast_service import forecast_for_location

router = Router(name="menu")
LOCATION_BUTTONS = {labels[0] for labels in LABELS.values()}
TODAY_BUTTONS = {labels[1] for labels in LABELS.values()}
TOMORROW_BUTTONS = {labels[2] for labels in LABELS.values()}


@router.message(F.text.in_(LOCATION_BUTTONS))
async def choose_location(message: Message) -> None:
    if not message.from_user:
        return
    user = await get_or_create_user(
        message.from_user.id, normalize_language(message.from_user.language_code)
    )
    prompts = {
        "ru": "Отправь геолокацию или введи название города.",
        "en": "Share your location or enter a city name.",
    }
    await message.answer(
        prompts.get(user.language, prompts["en"]),
        reply_markup=location_keyboard(user.language),
    )


@router.message(F.text.in_(TODAY_BUTTONS | TOMORROW_BUTTONS))
async def show_forecast(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    user = await get_or_create_user(
        message.from_user.id, normalize_language(message.from_user.language_code)
    )
    location = await get_location(message.from_user.id)
    if location is None:
        await message.answer(
            "Сначала выбери место: нажми «📍 Место»."
            if user.language == "ru" else "Set your location first: tap Location.",
            reply_markup=main_menu(user.language),
        )
        return
    tomorrow = message.text in TOMORROW_BUTTONS
    days = forecast_for_location(
        location.latitude, location.longitude, location.timezone, 2
    )
    day, events = days[1 if tomorrow else 0]
    titles = {"ru": ("Сегодня", "Завтра"), "en": ("Today", "Tomorrow")}
    title = titles.get(user.language, titles["en"])[1 if tomorrow else 0]
    sunrise = events.sunrise.strftime("%H:%M") if events.sunrise else "—"
    sunset = events.sunset.strftime("%H:%M") if events.sunset else "—"
    event_labels = {
        "ru": ("Рассвет", "Закат"), "en": ("Sunrise", "Sunset"),
        "es": ("Amanecer", "Atardecer"), "de": ("Sonnenaufgang", "Sonnenuntergang"),
        "fr": ("Lever du soleil", "Coucher du soleil"),
        "pt": ("Nascer do sol", "Pôr do sol"), "it": ("Alba", "Tramonto"),
        "tr": ("Gün doğumu", "Gün batımı"), "zh": ("日出", "日落"),
        "ja": ("日の出", "日の入り"),
    }
    sunrise_label, sunset_label = event_labels.get(user.language, event_labels["en"])
    await message.answer(
        f"📍 <b>{location.name}</b>\n{title}, {day:%d.%m.%Y}"
        f"\n🌅 {sunrise_label}: <b>{sunrise}</b>\n🌇 {sunset_label}: <b>{sunset}</b>",
        reply_markup=main_menu(user.language),
    )
