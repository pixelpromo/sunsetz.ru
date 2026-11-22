# Yandex Cloud serverless migration

Status: in progress on `feat/yandex-serverless`. The existing `main` branch remains unchanged.

## Current branch status

- Added an HTTP entry point at `app.serverless.webhook.handler` for Yandex Cloud Functions.
- The handler validates Telegram's `X-Telegram-Bot-Api-Secret-Token` header, parses JSON/Base64 request bodies, and passes the update to the existing aiogram routers.
- Added webhook request parsing tests and a root `requirements.txt` for function packaging.
- Added the official YDB Python SDK, invocation-scoped async driver/session-pool bootstrap, YDB endpoint/database settings, and an initial table/index schema.
- Removed the unused Redis dependency, setting, and local Compose service.
- **Not ready to deploy:** existing handlers still use SQLAlchemy with PostgreSQL. The YDB connection bootstrap, initial schema, repository operations, and primary user-facing handlers now use YDB. City-name search and the reminder planner/dispatcher still need migration and live-database verification. The webhook is not ready for production until those pieces and a Telegram smoke test pass.

## Goal

Run Catch The Sun without a permanently running process or a managed PostgreSQL/Redis pair. Keep the existing product behavior where practical: Telegram updates, one saved location per user, local sunrise/sunset calculations, and independent reminder settings.

## Target shape

- **Telegram webhook -> Yandex Cloud Function:** one invocation handles one Telegram update. No long-running polling loop.
- **YDB Serverless:** persistent user, location, reminder-preference, and delivery-state storage. Do not use SQLite or files in the function's writable filesystem as persistent storage.
- **Timer trigger -> reminder function:** invoke on a fixed interval; the function finds due reminders, claims them safely, sends Telegram messages, and records outcomes. No always-on worker.
- **Astral:** retain local astronomical calculations; no sunrise/sunset API is needed.
- **City selection:** keep GPS as a first-class path. Decide the city-search data source separately; do not require a PostgreSQL GeoNames import as part of function startup.
- **Secrets:** store the rotated Telegram bot token and YDB connection settings in Yandex Cloud secret/environment configuration. Never commit secrets.

## Function configuration (after YDB migration)

- Runtime: Python 3.12, after confirming the currently supported Yandex Cloud runtime.
- Entry point: `app.serverless.webhook.handler`.
- Dependencies: install from the root `requirements.txt`.
- Environment variables: `BOT_TOKEN`, `WEBHOOK_SECRET`, and the eventual YDB connection/endpoint settings.
- Set Telegram webhook with the same secret token configured as `WEBHOOK_SECRET`. Do not send the token in chat or commit it.
- Do not configure the webhook against this branch until the YDB adapter is complete; current message handlers expect PostgreSQL.

## Migration sequence

1. [x] Add a serverless entry point and webhook request parsing tests without changing the existing polling entry point.
2. [ ] Introduce a small storage interface for user, location, and reminder operations used by handlers.
   - [x] Add invocation-scoped YDB driver and query-session-pool bootstrap.
   - [x] Add initial YDB schema for users, one primary location, preferences, and reminder jobs.
   - [ ] Migrate remaining city lookup and reminder scheduling/delivery paths; verify all YQL against a live YDB database.
3. [ ] Implement that interface with YDB and add table/index creation instructions.
   - [x] Add initial schema SQL and due-job index definition.
4. [ ] Adapt reminder planning/delivery to bounded function invocations and safe job claiming; make retries and duplicate-delivery behavior explicit.
5. [ ] Replace PostgreSQL-only city import/search assumptions with the chosen city lookup strategy.
6. [ ] Add deployment configuration and a concise Yandex Cloud setup guide.
7. [ ] Run the full test suite and review the diff before considering any changes to `main`.

## Important constraints and open checks

- Cloud Functions are stateless and can be invoked concurrently. Every invocation must tolerate retries and concurrent execution.
- The webhook handler must validate the configured secret token. It currently returns 503 if `WEBHOOK_SECRET` is absent and 403 for an invalid/missing request header.
- A timer-triggered function must have a bounded execution time and a batch limit.
- Telegram message delivery and a database write cannot be made one atomic transaction. A crash between sending and recording success can still produce a duplicate; the design should minimize and document this.
- Confirm current Yandex Cloud runtime, trigger limits, YDB pricing/free allowances, region, and network access before deployment. Do not promise that the service will remain free.
- Keep `main` intact until the serverless branch passes tests and a real Telegram smoke test.

## Deliberately not included

No Kubernetes, Docker Compose in production, Redis, PostgreSQL server, continuously running worker, or separate VPS.
