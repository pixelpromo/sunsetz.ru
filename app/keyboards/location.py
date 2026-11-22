from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def location_keyboard(language: str = "ru") -> ReplyKeyboardMarkup:
    if language == "en":
        city, gps, cancel = "Enter city", "📍 Share location", "Cancel"
    else:
        city, gps, cancel = "Ввести город", "📍 Отправить геолокацию", "Отмена"
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=city)],
            [KeyboardButton(text=gps, request_location=True)],
            [KeyboardButton(text=cancel)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
