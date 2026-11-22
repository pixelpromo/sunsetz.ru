# Catch The Sun

Telegram bot for local sunrise and sunset times, forecasts for today and tomorrow, and configurable reminders.

## Current implementation

- Python 3.12+ and aiogram 3
- PostgreSQL + SQLAlchemy 2 for the current polling deployment
- Astral for astronomical calculations
- IANA time zones via `zoneinfo`
- TimezoneFinder for GPS time-zone detection
- GeoNames `cities5000` local city catalog
- Docker Compose for local development
- GitHub Actions test workflow

The current application is still the original polling/PostgreSQL implementation. The Yandex Cloud serverless migration is being developed separately on the `feat/yandex-serverless` branch; see [the migration plan](docs/yandex-serverless-migration.md). Do not deploy this branch to Yandex Cloud yet.

## Implemented

- Telegram `/start` onboarding with automatic language detection for Russian, English, Spanish, German, French, Portuguese, Italian, Turkish, Simplified Chinese, and Japanese.
- Main menu with location, today, tomorrow, reminders, and settings entries.
- GPS location capture and time-zone detection.
- Local city search backed by the GeoNames import utility.
- Astral sunrise/sunset calculations for the selected location's local date.
- Independent sunrise and sunset reminder preferences, defaulting to enabled 30-minute reminders.
- Quick reminder offsets: 5, 10, 15, 20, 30, 45, and 60 minutes.
- PostgreSQL-backed reminder jobs with duplicate protection, worker locking, retries, and stale-event cancellation.

## Local setup on macOS

1. Install Docker Desktop.
2. Copy `.env.example` to `.env`.
3. Set `BOT_TOKEN` to a **new, rotated token** from @BotFather.
4. Set a strong local `POSTGRES_PASSWORD` in `.env`.
5. Start services: `docker compose up --build -d`.
6. Import cities: `docker compose run --rm bot python -m scripts.import_cities`.
7. Follow bot logs: `docker compose logs -f bot`.

The GeoNames import downloads `cities5000.zip` from https://download.geonames.org/export/dump/. GeoNames data is provided under CC BY 4.0; attribution is required.

## Notes before production

- Run Alembic migrations rather than relying on development `create_all` schema initialization.
- Add full translations for every menu, error, and reminder string; some current flows still use Russian/English fallback text.
- Add reverse geocoding for friendly GPS place names.
- Expand custom reminder offsets to the full 1–180 minute range (the current UI exposes quick presets).
- Add tests for database scheduling, callbacks, city search, and worker retry/idempotency behavior.
- Review Telegram delivery semantics: a process crash immediately after Telegram accepts a message and before the sent status commits can still result in a duplicate delivery.

## Security

Never commit `.env`, bot tokens, passwords, or private keys. Rotate any Telegram token that has been exposed in chat or source control.
