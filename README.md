# Catch The Sun

Telegram bot for local sunrise and sunset times, forecasts for today and tomorrow, and configurable reminders.

## Current architecture on feat/yandex-serverless

- Python 3.12+ and aiogram 3
- Yandex Database (YDB) for users, locations, reminder preferences and delivery jobs
- Yandex Cloud Timer Function polls Telegram updates through `tg.pixelplus.ru` and also plans/delivers reminders
- Astral for local astronomical calculations
- TimezoneFinder for GPS time-zone detection
- Open-Meteo Geocoding API for city-name search
- GitHub Actions tests

The serverless implementation is developed on `feat/yandex-serverless`. The `main` branch is intentionally unchanged. See [the migration and deployment guide](docs/yandex-serverless-migration.md).

## Implemented in the feature branch

- Telegram `/start` onboarding and language selection (10 languages)
- Main menu with location, today, tomorrow, reminders and settings
- GPS location capture and time-zone detection
- City search and selection, with selected city cached in YDB
- Sunrise/sunset calculations for the selected location's local date
- Independent sunrise and sunset reminder preferences
- Quick reminder offsets and custom `/offset sunrise|sunset MINUTES` command
- Deterministic reminder job IDs, bounded timer batches and retry handling
- Telegram long polling via the `getUpdates` method through `tg.pixelplus.ru`

## Configuration

Set these variables in the runtime environment (or a local `.env` file):

- `BOT_TOKEN` — Telegram bot token (rotate any token previously exposed in chat)
- `YDB_ENDPOINT` — YDB endpoint
- `YDB_DATABASE` — YDB database path
- `TG_PROXY_KEY` — required secret key for the `tg.pixelplus.ru` Telegram Bot API gateway. Both `getUpdates` and outgoing Bot API calls use this gateway.
- `LOG_LEVEL` — optional, defaults to `INFO`

YDB credentials are resolved by the official YDB SDK from the runtime environment. For local development, use a service account authorized to access the database.

## Local development

1. Install Python 3.12.
2. Install dependencies with `python -m pip install -e ".[dev]"`.
3. Configure `.env` with `BOT_TOKEN`, `YDB_ENDPOINT`, and `YDB_DATABASE`, plus YDB credentials.
4. Start long polling with `python -m app.main`.

The local polling entry point uses the same YDB-backed handlers as Cloud Functions. It does not require PostgreSQL.

## Tests

Run `pytest`. GitHub Actions runs the same suite on pushes to `main` and `feat/yandex-serverless`.

## Telegram gateway and polling

The bot uses `http://tg.pixelplus.ru/sendMessage.php` for both `getUpdates` and all replies. Telegram's webhook must be deleted once before enabling polling; this has already been done for the current bot. Do not call `setWebhook` again. Configure the existing Yandex timer function (`app.scheduler.worker.timer_handler`) to run every minute. Each invocation waits up to 20 seconds for updates, handles up to 100, acknowledges only successfully handled updates, and then sends due reminders. Keep exactly one active timer trigger/poller for this bot; Telegram does not allow simultaneous polling consumers.

The gateway supports JSON methods only and does not support file uploads. Its HTTP transport is unencrypted: the bot token and gateway key travel in request headers without TLS. Keep both values only in Yandex Function secrets/environment configuration.

## Security

Never commit `.env`, bot tokens, passwords or private keys. Store secrets in the cloud secret/environment configuration and rotate any Telegram token exposed in chat or source control.
