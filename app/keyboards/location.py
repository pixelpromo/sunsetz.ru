from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

CITY_LABELS = {
    "ru": ("Ввести город", "📍 Отправить геолокацию"),
    "en": ("Enter city", "📍 Share location"),
    "es": ("Introducir ciudad", "📍 Compartir ubicación"),
    "de": ("Stadt eingeben", "📍 Standort teilen"),
    "fr": ("Saisir une ville", "📍 Partager la position"),
    "pt": ("Inserir cidade", "📍 Partilhar localização"),
    "it": ("Inserisci città", "📍 Condividi posizione"),
    "tr": ("Şehir gir", "📍 Konumu paylaş"),
    "zh": ("输入城市", "📍 分享位置"),
    "ja": ("都市を入力", "📍 位置情報を共有"),
}


def location_keyboard(language: str = "ru") -> ReplyKeyboardMarkup:
    city, gps = CITY_LABELS.get(language, CITY_LABELS["ru"])
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=city)],
            [KeyboardButton(text=gps, request_location=True)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
