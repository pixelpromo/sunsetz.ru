from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from astral import Observer
from astral.sun import sun


@dataclass(frozen=True, slots=True)
class SunEvents:
    """Sun events for one local calendar date.

    Values are timezone-aware datetimes in the requested IANA timezone.
    A value is None when the sun does not rise or set on that date.
    """

    sunrise: datetime | None
    sunset: datetime | None


def calculate_sun_events(
    latitude: float,
    longitude: float,
    local_date: date,
    timezone: str,
) -> SunEvents:
    """Calculate sunrise and sunset locally, without an external API."""
    if not -90 <= latitude <= 90:
        raise ValueError("latitude must be between -90 and 90")
    if not -180 <= longitude <= 180:
        raise ValueError("longitude must be between -180 and 180")

    try:
        tz = ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown IANA timezone: {timezone}") from exc

    observer = Observer(latitude=latitude, longitude=longitude)
    try:
        events = sun(observer, date=local_date, tzinfo=tz)
    except ValueError:
        # Astral raises ValueError when sunrise/sunset do not occur.
        return SunEvents(sunrise=None, sunset=None)

    return SunEvents(
        sunrise=events.get("sunrise"),
        sunset=events.get("sunset"),
    )
