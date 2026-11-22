"""YDB-backed persistence operations used by serverless handlers.

Each public operation owns a short-lived invocation-scoped YDB pool. Values are
always passed as YQL parameters; user input is never interpolated into queries.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import ydb

from app.database.ydb import execute, ydb_pool


@dataclass(frozen=True)
class UserRecord:
    telegram_id: int
    language: str
    language_source: str
    is_active: bool


@dataclass(frozen=True)
class LocationRecord:
    telegram_id: int
    name: str
    country_code: str | None
    latitude: float
    longitude: float
    timezone: str
    source: str


@dataclass(frozen=True)
class SettingRecord:
    event_type: str
    enabled: bool
    offset_minutes: int


def _first_row(result_sets: list[Any]) -> Any | None:
    for result_set in result_sets:
        rows = getattr(result_set, "rows", ())
        if rows:
            return rows[0]
    return None


def _value(row: Any, key: str, default: Any = None) -> Any:
    try:
        return getattr(row, key)
    except AttributeError:
        try:
            return row[key]
        except (KeyError, TypeError):
            return default


async def get_or_create_user(telegram_id: int, language: str) -> UserRecord:
    async with ydb_pool() as pool:
        rows = await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            SELECT telegram_id, language, language_source, is_active
            FROM users WHERE telegram_id = $telegram_id;
            """,
            {"$telegram_id": telegram_id},
        )
        row = _first_row(rows)
        if row is None:
            await execute(
                pool,
                """
                DECLARE $telegram_id AS Int64;
                DECLARE $language AS Utf8;
                UPSERT INTO users
                    (telegram_id, language, language_source, is_active, created_at)
                VALUES
                    ($telegram_id, $language, "telegram", true, CurrentUtcTimestamp());
                """,
                {"$telegram_id": telegram_id, "$language": language},
            )
            for event_type in ("sunrise", "sunset"):
                await execute(
                    pool,
                    """
                    DECLARE $telegram_id AS Int64;
                    DECLARE $event_type AS Utf8;
                    UPSERT INTO notification_settings
                        (telegram_id, event_type, enabled, offset_minutes)
                    VALUES ($telegram_id, $event_type, true, 30);
                    """,
                    {"$telegram_id": telegram_id, "$event_type": event_type},
                )
            return UserRecord(telegram_id, language, "telegram", True)
        stored_language = _value(row, "language")
        source = _value(row, "language_source")
        active = bool(_value(row, "is_active", True))
        if source != "manual" and stored_language != language:
            await execute(
                pool,
                """
                DECLARE $telegram_id AS Int64;
                DECLARE $language AS Utf8;
                UPDATE users SET language = $language
                WHERE telegram_id = $telegram_id AND language_source != "manual";
                """,
                {"$telegram_id": telegram_id, "$language": language},
            )
            stored_language = language
        return UserRecord(telegram_id, stored_language, source, active)


async def set_language(telegram_id: int, language: str) -> None:
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            DECLARE $language AS Utf8;
            UPSERT INTO users (telegram_id, language, language_source, is_active, created_at)
            VALUES ($telegram_id, $language, "manual", true, CurrentUtcTimestamp());
            """,
            {"$telegram_id": telegram_id, "$language": language},
        )


async def get_location(telegram_id: int) -> LocationRecord | None:
    async with ydb_pool() as pool:
        rows = await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            SELECT telegram_id, name, country_code, latitude, longitude, timezone, source
            FROM locations WHERE telegram_id = $telegram_id;
            """,
            {"$telegram_id": telegram_id},
        )
    row = _first_row(rows)
    if row is None:
        return None
    return LocationRecord(
        telegram_id=telegram_id, name=_value(row, "name"),
        country_code=_value(row, "country_code"),
        latitude=float(_value(row, "latitude")),
        longitude=float(_value(row, "longitude")),
        timezone=_value(row, "timezone"), source=_value(row, "source"),
    )


async def set_location(
    telegram_id: int, *, name: str, latitude: float, longitude: float,
    timezone_name: str, source: str, country_code: str | None = None,
) -> None:
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            DECLARE $name AS Utf8;
            DECLARE $country_code AS Utf8;
            DECLARE $latitude AS Double;
            DECLARE $longitude AS Double;
            DECLARE $timezone AS Utf8;
            DECLARE $source AS Utf8;
            UPSERT INTO locations
                (telegram_id, name, country_code, latitude, longitude, timezone, source)
            VALUES
                ($telegram_id, $name, $country_code, $latitude, $longitude, $timezone, $source);
            UPDATE notification_jobs SET status = "cancelled"
            WHERE telegram_id = $telegram_id AND status = "pending";
            """,
            {"$telegram_id": telegram_id, "$name": name,
             "$country_code": country_code or "", "$latitude": latitude,
             "$longitude": longitude, "$timezone": timezone_name, "$source": source},
        )


async def get_settings(telegram_id: int) -> list[SettingRecord]:
    async with ydb_pool() as pool:
        rows = await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            SELECT event_type, enabled, offset_minutes
            FROM notification_settings WHERE telegram_id = $telegram_id;
            """,
            {"$telegram_id": telegram_id},
        )
    return [
        SettingRecord(_value(row, "event_type"), bool(_value(row, "enabled")),
                      int(_value(row, "offset_minutes")))
        for result_set in rows for row in getattr(result_set, "rows", ())
    ]


async def update_setting(
    telegram_id: int, event_type: str, *, enabled: bool | None = None,
    offset_minutes: int | None = None,
) -> None:
    if event_type not in {"sunrise", "sunset"}:
        raise ValueError("Unsupported event type")
    current = next((item for item in await get_settings(telegram_id)
                    if item.event_type == event_type), None)
    if current is None:
        raise LookupError("Notification setting does not exist")
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            DECLARE $event_type AS Utf8;
            DECLARE $enabled AS Bool;
            DECLARE $offset_minutes AS Int32;
            UPSERT INTO notification_settings
                (telegram_id, event_type, enabled, offset_minutes)
            VALUES ($telegram_id, $event_type, $enabled, $offset_minutes);
            UPDATE notification_jobs SET status = "cancelled"
            WHERE telegram_id = $telegram_id AND event_type = $event_type
              AND status = "pending";
            """,
            {"$telegram_id": telegram_id, "$event_type": event_type,
             "$enabled": current.enabled if enabled is None else enabled,
             "$offset_minutes": (current.offset_minutes if offset_minutes is None
             else offset_minutes, ydb.PrimitiveType.Int32)},
        )
