from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

LABELS = {
    "ru": ["📍 Место", "🌅 Сегодня", "🌇 Завтра", "🔔 Уведомления", "⚙️ Настройки"],
    "en": ["📍 Location", "🌅 Today", "🌇 Tomorrow", "🔔 Reminders", "⚙️ Settings"],
    "es": ["📍 Ubicación", "🌅 Hoy", "🌇 Mañana", "🔔 Avisos", "⚙️ Ajustes"],
    "de": ["📍 Ort", "🌅 Heute", "🌇 Morgen", "🔔 Erinnerungen", "⚙️ Einstellungen"],
    "fr": ["📍 Lieu", "🌅 Aujourd'hui", "🌇 Demain", "🔔 Rappels", "⚙️ Réglages"],
    "pt": ["📍 Local", "🌅 Hoje", "🌇 Amanhã", "🔔 Avisos", "⚙️ Definições"],
    "it": ["📍 Luogo", "🌅 Oggi", "🌇 Domani", "🔔 Promemoria", "⚙️ Impostazioni"],
    "tr": ["📍 Konum", "🌅 Bugün", "🌇 Yarın", "🔔 Hatırlatmalar", "⚙️ Ayarlar"],
    "zh": ["📍 位置", "🌅 今天", "🌇 明天", "🔔 提醒", "⚙️ 设置"],
    "ja": ["📍 場所", "🌅 今日", "🌇 明日", "🔔 リマインダー", "⚙️ 設定"],
}


def main_menu(language: str = "ru") -> ReplyKeyboardMarkup:
    labels = LABELS.get(language, LABELS["ru"])
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=labels[0])],
            [KeyboardButton(text=labels[1]), KeyboardButton(text=labels[2])],
            [KeyboardButton(text=labels[3]), KeyboardButton(text=labels[4])],
        ],
        resize_keyboard=True,
    )
