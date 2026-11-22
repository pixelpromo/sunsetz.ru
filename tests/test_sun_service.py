from datetime import date
from zoneinfo import ZoneInfo

import pytest

from app.services.sun_service import calculate_sun_events


def test_calculates_sunrise_and_sunset_for_london() -> None:
    result = calculate_sun_events(
        latitude=51.5072,
        longitude=-0.1276,
        local_date=date(2026, 6, 21),
        timezone="Europe/London",
    )

    assert result.sunrise is not None
    assert result.sunset is not None
    assert result.sunrise.tzinfo == ZoneInfo("Europe/London")
    assert result.sunset.tzinfo == ZoneInfo("Europe/London")
    assert result.sunrise < result.sunset


def test_rejects_invalid_coordinates() -> None:
    with pytest.raises(ValueError, match="latitude"):
        calculate_sun_events(91, 0, date(2026, 6, 21), "UTC")


def test_rejects_unknown_timezone() -> None:
    with pytest.raises(ValueError, match="Unknown IANA timezone"):
        calculate_sun_events(0, 0, date(2026, 6, 21), "Mars/Olympus")
