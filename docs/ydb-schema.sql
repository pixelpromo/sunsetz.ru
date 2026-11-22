-- Run each CREATE statement separately in the YDB query editor.
-- Table names are intentionally unqualified; set the database path in YDB.

CREATE TABLE users (
    telegram_id Int64 NOT NULL,
    language Utf8,
    language_source Utf8,
    is_active Bool,
    created_at Timestamp,
    PRIMARY KEY (telegram_id)
);

CREATE TABLE locations (
    telegram_id Int64 NOT NULL,
    name Utf8,
    country_code Utf8,
    latitude Double,
    longitude Double,
    timezone Utf8,
    source Utf8,
    PRIMARY KEY (telegram_id)
);

CREATE TABLE notification_settings (
    telegram_id Int64 NOT NULL,
    event_type Utf8 NOT NULL,
    enabled Bool,
    offset_minutes Int32,
    PRIMARY KEY (telegram_id, event_type)
);

CREATE TABLE notification_jobs (
    job_id Utf8 NOT NULL,
    telegram_id Int64,
    event_type Utf8,
    event_at Timestamp,
    scheduled_at Timestamp,
    location_name Utf8,
    timezone Utf8,
    status Utf8,
    attempts Int32,
    locked_at Timestamp,
    lock_token Utf8,
    last_error Utf8,
    sent_at Timestamp,
    PRIMARY KEY (job_id)
);

-- Required for bounded due-job scans in the timer-triggered function.
CREATE INDEX idx_notification_jobs_due
ON notification_jobs (status, scheduled_at) GLOBAL SYNC;


-- Short-lived cache of geocoding results used by Telegram city-selection buttons.
CREATE TABLE city_lookup (
    geoname_id Int64 NOT NULL,
    name Utf8,
    country_code Utf8,
    admin1 Utf8,
    latitude Double,
    longitude Double,
    timezone Utf8,
    PRIMARY KEY (geoname_id)
);
