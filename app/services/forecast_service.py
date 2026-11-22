from datetime import date, timedelta
from zoneinfo import ZoneInfo

from app.services.sun_service import calculate_sun_events


def forecast_for_location(latitude: float, longitude: float, timezone: str, days: int = 2):
    local_today = date.today()  # Caller should use the location's local date below.
    local_today = __import__("datetime").datetime.now(ZoneInfo(timezone)).date()
    return [
        (day, calculate_sun_events(latitude, longitude, day, timezone))
        for day in (local_today + timedelta(days=offset) for offset in range(days))
    ]
