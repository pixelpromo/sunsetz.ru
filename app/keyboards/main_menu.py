from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def main_menu(language: str = "ru") -> ReplyKeyboardMarkup:
    labels = {
        "ru": ["📍 Место", "🌅 Сегодня", "🌇 Завтра", "🔔 Уведомления", "⚙️ Настройки"],
        "en": ["📍 Location", "🌅 Today", "🌇 Tomorrow", "🔔 Reminders", "⚙️ Settings"],
    }
    rows = labels.get(language, labels["ru"])
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=rows[0], request_location=False)],
            [KeyboardButton(text=rows[1]), KeyboardButton(text=rows[2])],
            [KeyboardButton(text=rows[3]), KeyboardButton(text=rows[4])],
        ],
        resize_keyboard=True,
    )
