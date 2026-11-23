# Catch The Sun

Telegram bot for local sunrise and sunset times, forecasts for today and tomorrow, and configurable reminders.

## Current architecture on feat/yandex-serverless

- Python 3.12+ and aiogram 3
- Always-on Yandex Compute Cloud VM running the bot container
- Continuous aiogram long polling through `tg.pixelplus.ru` for both incoming updates and outgoing Bot API calls
- Yandex Cloud Timer Function for reminder planning and delivery only (it does not poll Telegram)
- Yandex Database (YDB) for users, locations, reminder preferences and delivery jobs
- Astral for local astronomical calculations
- TimezoneFinder for GPS time-zone detection
- Open-Meteo Geocoding API for city-name search
- GitHub Actions tests

The serverless implementation is developed on `feat/yandex-serverless`. The `main` branch is intentionally unchanged. See [the deployment guide](docs/yandex-serverless-migration.md).

## Implemented in the feature branch

- Telegram `/start` onboarding and language selection (10 languages)
- Main menu with location, today, tomorrow, reminders and settings
- GPS location capture and time-zone detection
- City search and selection, with selected city cached in YDB
- Sunrise/sunset calculations for the selected location's local date
- Independent sunrise and sunset reminder preferences
- Quick reminder offsets and custom `/offset sunrise|sunset MINUTES` command
- Deterministic reminder job IDs, bounded timer batches and retry handling
- Continuous Telegram long polling through `tg.pixelplus.ru`

## Configuration

Set these variables in the runtime environment (or a local `.env` file):

- `BOT_TOKEN` — Telegram bot token
- `TG_PROXY_KEY` — required secret key for the `tg.pixelplus.ru` Telegram Bot API gateway. Both `getUpdates` and outgoing Bot API calls use this gateway.
- `YDB_ENDPOINT` — YDB endpoint
- `YDB_DATABASE` — YDB database path
- `LOG_LEVEL` — optional, defaults to `INFO`

YDB credentials are resolved by the official YDB SDK from the runtime environment. Attach an appropriately authorized service account to the VM, or configure supported YDB credentials for the host. Never put credentials in the repository.

## Run continuously on a VM

1. Create an always-on Yandex Compute Cloud VM and attach a service account with access to the YDB database.
2. Install Docker Engine and the Docker Compose plugin.
3. Clone this repository and check out `feat/yandex-serverless`.
4. Copy `.env.example` to `.env`; fill in `BOT_TOKEN`, `TG_PROXY_KEY`, `YDB_ENDPOINT`, and `YDB_DATABASE`.
5. Start the bot with `docker compose up -d --build`.
6. Check startup with `docker compose logs -f bot`. The process should log the bot username and remain running.
7. Keep the existing Cloud Function timer enabled for reminders. Its current published version must use the reminder-only `app.scheduler.worker.timer_handler` entry point before starting the VM poller, so there is exactly one `getUpdates` consumer.

The Compose service uses `restart: unless-stopped`, so Docker restarts it after a process or VM restart. Do not run a second copy of the bot or another polling consumer.

## Reminder timer

The existing Yandex Cloud timer invokes `app.scheduler.worker.timer_handler` once per minute. This function plans and sends due reminders only; it must not call `getUpdates`. Keep its `BOT_TOKEN`, `TG_PROXY_KEY`, YDB settings and service-account permissions configured. The VM process handles interactive Telegram messages continuously, without waiting for the timer interval.

## Gateway limitations and security

The gateway supports JSON Bot API methods only and does not support file uploads. Its HTTP transport is unencrypted: the bot token and gateway key travel in request headers without TLS. Restrict VM access, do not expose the service publicly, and keep both values only in the VM's protected `.env` file and Yandex Function secret/environment configuration.

## Tests

Run `pytest`. GitHub Actions runs the suite on pushes to `main` and `feat/yandex-serverless`.

## Security

Never commit `.env`, bot tokens, passwords or private keys. Rotate any Telegram token previously exposed in chat or source control.
