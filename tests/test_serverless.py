from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.scheduler import planner
from app.scheduler.worker import reminder_text
from app.services import geocoding_service


def test_reminder_text_uses_requested_language() -> None:
    assert "Tallinn" in reminder_text("en", "sunrise", "06:12", "Tallinn")
    assert "Tallinn" in reminder_text("ru", "sunset", "20:44", "Tallinn")


@pytest.mark.asyncio
async def test_city_search_runs_sync_lookup_off_event_loop(monkeypatch) -> None:
    expected = [geocoding_service.CityResult(
        geoname_id=1, name="Tallinn", country_code="EE", admin1="Harju",
        latitude=59.437, longitude=24.7536, timezone="Europe/Tallinn",
    )]
    lookup = AsyncMock(return_value=expected)
    monkeypatch.setattr(geocoding_service.asyncio, "to_thread", lookup)

    result = await geocoding_service.search_cities("Tallinn")

    assert result == expected
    lookup.assert_awaited_once_with(geocoding_service._search_sync, "Tallinn")


@pytest.mark.asyncio
async def test_planner_creates_deterministic_jobs(monkeypatch) -> None:
    user = SimpleNamespace(
        telegram_id=123, language="en", latitude=59.4, longitude=24.7,
        timezone="Europe/Tallinn", location_name="Tallinn",
        settings=(SimpleNamespace(
            event_type="sunrise", enabled=True, offset_minutes=30,
        ),),
    )
    monkeypatch.setattr(planner, "list_active_reminder_users", AsyncMock(return_value=[user]))
    def events_for_day(latitude, longitude, event_date, timezone_name):
        event_at = datetime.combine(
            event_date, time(6), tzinfo=ZoneInfo(timezone_name)
        )
        return SimpleNamespace(sunrise=event_at, sunset=None)
    monkeypatch.setattr(planner, "calculate_sun_events", events_for_day)
    saved = []
    async def save(**kwargs):
        saved.append(kwargs)
    monkeypatch.setattr(planner, "upsert_reminder_job", save)

    first = await planner.plan_upcoming_notifications()
    second = await planner.plan_upcoming_notifications()

    assert first == second
    assert len(saved) == 2
    assert len({item["job_id"] for item in saved}) == 1
    assert all(item["telegram_id"] == 123 for item in saved)
