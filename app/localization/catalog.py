SUPPORTED_LANGUAGES = {"ru", "en", "es", "de", "fr", "pt", "it", "tr", "zh", "ja"}

MESSAGES = {
    "ru": {"welcome": "Привет! Я Catch The Sun 🌅\nПомогу узнать время рассвета и заката и напомню о них заранее."},
    "en": {"welcome": "Hello! I'm Catch The Sun 🌅\nI'll help you find sunrise and sunset times and remind you in advance."},
    "es": {"welcome": "¡Hola! Soy Catch The Sun 🌅\nTe ayudaré a conocer las horas del amanecer y del atardecer y te avisaré con antelación."},
    "de": {"welcome": "Hallo! Ich bin Catch The Sun 🌅\nIch zeige dir Sonnenaufgang und Sonnenuntergang und erinnere dich rechtzeitig daran."},
    "fr": {"welcome": "Bonjour ! Je suis Catch The Sun 🌅\nJe t'aiderai à connaître les heures du lever et du coucher du soleil et à recevoir un rappel."},
    "pt": {"welcome": "Olá! Sou o Catch The Sun 🌅\nVou mostrar as horas do nascer e do pôr do sol e enviar lembretes."},
    "it": {"welcome": "Ciao! Sono Catch The Sun 🌅\nTi aiuterò a conoscere gli orari di alba e tramonto e ti invierò promemoria."},
    "tr": {"welcome": "Merhaba! Ben Catch The Sun 🌅\nGün doğumu ve gün batımı saatlerini öğrenmene ve önceden hatırlatma almana yardımcı olacağım."},
    "zh": {"welcome": "你好！我是 Catch The Sun 🌅\n我可以帮你查询日出和日落时间，并提前发送提醒。"},
    "ja": {"welcome": "こんにちは！Catch The Sun です 🌅\n日の出・日の入り時刻を確認し、事前にお知らせします。"},
}


def normalize_language(language_code: str | None) -> str:
    if not language_code:
        return "ru"
    language = language_code.replace("_", "-").split("-", maxsplit=1)[0].lower()
    return language if language in SUPPORTED_LANGUAGES else "ru"


def translate(language: str, key: str) -> str:
    return MESSAGES.get(language, MESSAGES["ru"]).get(key, MESSAGES["ru"][key])
