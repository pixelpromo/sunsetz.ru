"""Database-backed reminder planner and dispatcher."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from sqlalchemy import or_, select

from app.config.settings import get_settings
from app.database.models import Location, NotificationJob, User
from app.database.session import SessionFactory, init_database
from app.scheduler.planner import plan_upcoming_notifications

logger = logging.getLogger(__name__)


def reminder_text(language: str, event_type: str, event_time: str, place: str) -> str:
    templates = {
        "ru": {"sunrise": "🌅 Скоро рассвет в {place}! Солнце взойдёт в {time}.",
              "sunset": "🌇 Не пропусти прекрасный закат в {place}! Он будет в {time}."},
        "en": {"sunrise": "🌅 Sunrise in {place} is coming up at {time}.",
              "sunset": "🌇 Don't miss the sunset in {place} at {time}!"},
        "es": {"sunrise": "🌅 El sol saldrá en {place} a las {time}.",
              "sunset": "🌇 ¡No te pierdas la puesta de sol en {place} a las {time}!"},
        "de": {"sunrise": "🌅 Sonnenaufgang in {place} ist um {time}.",
              "sunset": "🌇 Verpasse den Sonnenuntergang in {place} um {time} nicht!"},
        "fr": {"sunrise": "🌅 Le soleil se lèvera à {place} à {time}.",
              "sunset": "🌇 Ne manquez pas le coucher du soleil à {place} à {time} !"},
        "pt": {"sunrise": "🌅 O sol nasce em {place} às {time}.",
              "sunset": "🌇 Não percas o pôr do sol em {place} às {time}!"},
        "it": {"sunrise": "🌅 Il sole sorgerà a {place} alle {time}.",
              "sunset": "🌇 Non perdere il tramonto a {place} alle {time}!"},
        "tr": {"sunrise": "🌅 {place} için gün doğumu saati {time}.",
              "sunset": "🌇 {place} konumunda saat {time} gün batımını kaçırma!"},
        "zh": {"sunrise": "🌅 {place} 日出时间为 {time}。",
              "sunset": "🌇 别错过 {place} {time} 的日落！"},
        "ja": {"sunrise": "🌅 {place}の日の出は{time}です。",
              "sunset": "🌇 {place}の日の入りは{time}です。"},
    }
    return templates.get(language, templates["ru"])[event_type].format(
        place=place, time=event_time
    )
