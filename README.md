# Catch The Sun

Telegram bot for local sunrise and sunset times, forecasts for today and tomorrow, and configurable reminders.

## MVP stack

- Python 3.12+
- aiogram 3
- PostgreSQL + SQLAlchemy 2 + Alembic
- Astral for astronomical calculations
- IANA time zones via `zoneinfo`
- Redis for cache/FSM (not the source of truth)
- Database-backed notification worker
- Docker Compose

## Current implementation

- Local sunrise/sunset calculation using Astral and IANA time zones.
- Initial unit tests for coordinates, time zones, and astronomical events.
- GitHub Actions workflow for tests and lint checks on pushes and pull requests to `main`.

## Development

1. Install Python 3.12 or newer.
2. Copy `.env.example` to `.env` and set your Telegram bot token.
3. Install dependencies: `python -m pip install -e ".[dev]"`
4. Start the bot: `python -m app.main`

Never commit `.env` or real credentials.

## Product scope

The MVP supports city search and GPS location, today/tomorrow forecasts, independent sunrise/sunset reminders, and 10 UI languages: Russian, English, Spanish, German, French, Portuguese, Italian, Turkish, Simplified Chinese, and Japanese.
