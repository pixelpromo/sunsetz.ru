"""YDB-backed persistence operations used by serverless handlers.

Each public operation owns a short-lived invocation-scoped YDB pool. Values are
always passed as YQL parameters; user input is never interpolated into queries.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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


@dataclass(frozen=True)
class ActiveReminderUser:
    telegram_id: int
    language: str
    latitude: float
    longitude: float
    timezone: str
    location_name: str
    settings: tuple[SettingRecord, ...]


@dataclass(frozen=True)
class ReminderJob:
    job_id: str
    telegram_id: int
    event_type: str
    event_at: datetime
    scheduled_at: datetime
    location_name: str
    timezone: str
    attempts: int
    language: str


async def list_active_reminder_users() -> list[ActiveReminderUser]:
    async with ydb_pool() as pool:
        rows = await execute(
            pool,
            """
            SELECT u.telegram_id AS telegram_id, u.language AS language,
                   l.latitude AS latitude, l.longitude AS longitude,
                   l.timezone AS timezone, l.name AS location_name,
                   s.event_type AS event_type, s.enabled AS enabled,
                   s.offset_minutes AS offset_minutes
            FROM users AS u
            INNER JOIN locations AS l ON u.telegram_id = l.telegram_id
            INNER JOIN notification_settings AS s ON u.telegram_id = s.telegram_id
            WHERE u.is_active = true;
            """,
        )
    users: dict[int, dict[str, Any]] = {}
    for result_set in rows:
        for row in getattr(result_set, "rows", ()):
            telegram_id = int(_value(row, "telegram_id"))
            entry = users.setdefault(telegram_id, {
                "language": _value(row, "language") or "ru",
                "latitude": float(_value(row, "latitude")),
                "longitude": float(_value(row, "longitude")),
                "timezone": _value(row, "timezone"),
                "location_name": _value(row, "location_name"),
                "settings": [],
            })
            entry["settings"].append(SettingRecord(
                _value(row, "event_type"), bool(_value(row, "enabled")),
                int(_value(row, "offset_minutes")),
            ))
    return [
        ActiveReminderUser(telegram_id=telegram_id, **data)
        for telegram_id, data in users.items()
    ]


async def upsert_reminder_job(
    *, job_id: str, telegram_id: int, event_type: str, event_at: datetime,
    scheduled_at: datetime, location_name: str, timezone_name: str,
) -> None:
    async with ydb_pool() as pool:
        existing = await execute(
            pool,
            """
            DECLARE $job_id AS Utf8;
            SELECT status FROM notification_jobs WHERE job_id = $job_id;
            """,
            {"$job_id": job_id},
        )
        row = _first_row(existing)
        status = _value(row, "status") if row is not None else None
        if status in {"sent", "processing", "failed"}:
            return
        if status == "pending":
            await execute(
                pool,
                """
                DECLARE $job_id AS Utf8;
                DECLARE $scheduled_at AS Timestamp;
                UPDATE notification_jobs SET scheduled_at = $scheduled_at
                WHERE job_id = $job_id AND status = "pending";
                """,
                {"$job_id": job_id, "$scheduled_at": scheduled_at},
            )
            return
        await execute(
            pool,
            """
            DECLARE $job_id AS Utf8;
            DECLARE $telegram_id AS Int64;
            DECLARE $event_type AS Utf8;
            DECLARE $event_at AS Timestamp;
            DECLARE $scheduled_at AS Timestamp;
            DECLARE $location_name AS Utf8;
            DECLARE $timezone AS Utf8;
            UPSERT INTO notification_jobs
                (job_id, telegram_id, event_type, event_at, scheduled_at,
                 location_name, timezone, status, attempts, last_error)
            VALUES
                ($job_id, $telegram_id, $event_type, $event_at, $scheduled_at,
                 $location_name, $timezone, "pending", 0, "");
            """,
            {"$job_id": job_id, "$telegram_id": telegram_id,
             "$event_type": event_type, "$event_at": event_at,
             "$scheduled_at": scheduled_at, "$location_name": location_name,
             "$timezone": timezone_name},
        )


async def claim_due_jobs(*, limit: int = 25, lock_token: str) -> list[ReminderJob]:
    """Atomically mark a bounded batch as processing, then read only our claim.

    The conditional UPDATE is a single YQL transaction. A unique token prevents
    another invocation from processing this invocation's claimed rows.
    """
    if not 1 <= limit <= 100:
        raise ValueError("Batch limit must be between 1 and 100")
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $now AS Timestamp;
            DECLARE $stale AS Timestamp;
            DECLARE $token AS Utf8;
            DECLARE $limit AS Int32;
            UPDATE notification_jobs
            SET status = "processing", locked_at = $now, lock_token = $token
            WHERE job_id IN (
                SELECT job_id FROM notification_jobs
                WHERE scheduled_at <= $now AND (
                    status = "pending" OR
                    (status = "processing" AND locked_at < $stale)
                )
                ORDER BY scheduled_at
                LIMIT $limit
            );
            """,
            {"$now": datetime.now(timezone.utc),
             "$stale": datetime.now(timezone.utc) - timedelta(minutes=5),
             "$token": lock_token, "$limit": (limit, ydb.PrimitiveType.Int32)},
        )
        rows = await execute(
            pool,
            """
            DECLARE $token AS Utf8;
            SELECT j.job_id AS job_id, j.telegram_id AS telegram_id,
                   j.event_type AS event_type, j.event_at AS event_at,
                   j.scheduled_at AS scheduled_at, j.location_name AS location_name,
                   j.timezone AS timezone, j.attempts AS attempts,
                   u.language AS language
            FROM notification_jobs AS j
            INNER JOIN users AS u ON j.telegram_id = u.telegram_id
            WHERE j.status = "processing" AND j.lock_token = $token;
            """,
            {"$token": lock_token},
        )
    return [
        ReminderJob(
            job_id=_value(row, "job_id"),
            telegram_id=int(_value(row, "telegram_id")),
            event_type=_value(row, "event_type"),
            event_at=_value(row, "event_at"),
            scheduled_at=_value(row, "scheduled_at"),
            location_name=_value(row, "location_name"),
            timezone=_value(row, "timezone"),
            attempts=int(_value(row, "attempts", 0)),
            language=_value(row, "language") or "ru",
        )
        for result_set in rows for row in getattr(result_set, "rows", ())
    ]


async def finish_reminder_job(
    job_id: str, *, status: str, attempts: int, last_error: str | None = None,
    sent_at: datetime | None = None, scheduled_at: datetime | None = None,
) -> None:
    if status not in {"sent", "failed", "cancelled", "pending"}:
        raise ValueError("Unsupported reminder job status")
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $job_id AS Utf8;
            DECLARE $status AS Utf8;
            DECLARE $attempts AS Int32;
            DECLARE $last_error AS Utf8;
            UPDATE notification_jobs
            SET status = $status, attempts = $attempts, last_error = $last_error,
                locked_at = NULL, lock_token = ""
            WHERE job_id = $job_id;
            """,
            {"$job_id": job_id, "$status": status,
             "$attempts": (attempts, ydb.PrimitiveType.Int32),
             "$last_error": last_error or ""},
        )
        if sent_at is not None:
            await execute(
                pool,
                """
                DECLARE $job_id AS Utf8;
                DECLARE $sent_at AS Timestamp;
                UPDATE notification_jobs SET sent_at = $sent_at
                WHERE job_id = $job_id;
                """,
                {"$job_id": job_id, "$sent_at": sent_at},
            )
        if scheduled_at is not None:
            await execute(
                pool,
                """
                DECLARE $job_id AS Utf8;
                DECLARE $scheduled_at AS Timestamp;
                UPDATE notification_jobs SET scheduled_at = $scheduled_at
                WHERE job_id = $job_id;
                """,
                {"$job_id": job_id, "$scheduled_at": scheduled_at},
            )


async def set_user_inactive(telegram_id: int) -> None:
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $telegram_id AS Int64;
            UPDATE users SET is_active = false WHERE telegram_id = $telegram_id;
            """,
            {"$telegram_id": telegram_id},
        )


@dataclass(frozen=True)
class CityRecord:
    geoname_id: int
    name: str
    country_code: str
    admin1: str
    latitude: float
    longitude: float
    timezone: str


async def cache_city(city: CityRecord) -> None:
    async with ydb_pool() as pool:
        await execute(
            pool,
            """
            DECLARE $geoname_id AS Int64;
            DECLARE $name AS Utf8;
            DECLARE $country_code AS Utf8;
            DECLARE $admin1 AS Utf8;
            DECLARE $latitude AS Double;
            DECLARE $longitude AS Double;
            DECLARE $timezone AS Utf8;
            UPSERT INTO city_lookup
                (geoname_id, name, country_code, admin1, latitude, longitude, timezone)
            VALUES
                ($geoname_id, $name, $country_code, $admin1, $latitude, $longitude, $timezone);
            """,
            {"$geoname_id": city.geoname_id, "$name": city.name,
             "$country_code": city.country_code, "$admin1": city.admin1,
             "$latitude": city.latitude, "$longitude": city.longitude,
             "$timezone": city.timezone},
        )


async def get_city(geoname_id: int) -> CityRecord | None:
    async with ydb_pool() as pool:
        rows = await execute(
            pool,
            """
            DECLARE $geoname_id AS Int64;
            SELECT geoname_id, name, country_code, admin1, latitude, longitude, timezone
            FROM city_lookup WHERE geoname_id = $geoname_id;
            """,
            {"$geoname_id": geoname_id},
        )
    row = _first_row(rows)
    if row is None:
        return None
    return CityRecord(
        geoname_id=int(_value(row, "geoname_id")),
        name=_value(row, "name"), country_code=_value(row, "country_code"),
        admin1=_value(row, "admin1"), latitude=float(_value(row, "latitude")),
        longitude=float(_value(row, "longitude")), timezone=_value(row, "timezone"),
    )
