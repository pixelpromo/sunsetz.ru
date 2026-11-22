# Yandex Cloud serverless migration

Status: implementation and unit tests are complete on `feat/yandex-serverless`; live Yandex Cloud integration is pending. The existing `main` branch remains unchanged.

## Current branch status

- Added an HTTP entry point at `app.serverless.webhook.handler` for Yandex Cloud Functions.
- The handler validates Telegram's `X-Telegram-Bot-Api-Secret-Token` header, parses JSON/Base64 request bodies, and passes the update to the existing aiogram routers.
- Added webhook request parsing tests and a root `requirements.txt` for function packaging.
- Added the official YDB Python SDK, invocation-scoped async driver/session-pool bootstrap, YDB endpoint/database settings, and an initial table/index schema.
- Removed the unused Redis dependency, setting, and local Compose service.
- YDB repositories now back user-facing handlers, city lookup cache, reminder planner, and bounded timer worker. City-name search uses Open-Meteo Geocoding. CI covers request parsing, parameter typing, geocoding wrapper, and deterministic planning. **Still not production-verified:** YQL and concurrent job claiming require live YDB integration tests; deployment and Telegram smoke tests require Yandex Cloud access.

## Goal

Run Catch The Sun without a permanently running process or a managed PostgreSQL/Redis pair. Keep the existing product behavior where practical: Telegram updates, one saved location per user, local sunrise/sunset calculations, and independent reminder settings.

## Target shape

- **Telegram webhook -> Yandex Cloud Function:** one invocation handles one Telegram update. No long-running polling loop.
- **YDB Serverless:** persistent user, location, reminder-preference, and delivery-state storage. Do not use SQLite or files in the function's writable filesystem as persistent storage.
- **Timer trigger -> reminder function:** invoke on a fixed interval; the function finds due reminders, claims them safely, sends Telegram messages, and records outcomes. No always-on worker.
- **Astral:** retain local astronomical calculations; no sunrise/sunset API is needed.
- **City selection:** GPS remains supported; city-name lookup uses Open-Meteo Geocoding and caches selected results in YDB.
- **Secrets:** store the rotated Telegram bot token and YDB connection settings in Yandex Cloud secret/environment configuration. Never commit secrets.

## Function configuration (after YDB migration)

- Runtime: Python 3.12, after confirming the currently supported Yandex Cloud runtime.
- Telegram HTTP entry point: `app.serverless.webhook.handler`.\n- Timer entry point: `app.scheduler.worker.timer_handler`.
- Dependencies: install from the root `requirements.txt`.
- Environment variables: `BOT_TOKEN`, `WEBHOOK_SECRET`, `YDB_ENDPOINT`, `YDB_DATABASE`, and `YDB_METADATA_CREDENTIALS=1`. Set these in function environment/secret configuration; never commit tokens. Attach a service account to both functions and grant it the `ydb.editor` role on the database (or its containing folder). The YDB SDK uses metadata credentials inside Cloud Functions.
- Set Telegram webhook with the same secret token configured as `WEBHOOK_SECRET`. Do not send the token in chat or commit it.
- Apply every statement in `docs/ydb-schema.sql` before enabling either function.\n- Configure a timer trigger for the timer function (start with a 1-minute interval and monitor duration).\n- Configure Telegram webhook only after a live YDB connectivity check and end-to-end test. Rotate any bot token previously exposed in chat before deployment.

## Migration sequence

1. [x] Add a serverless entry point and webhook request parsing tests with a YDB-backed local polling entry point.
2. [x] Introduce YDB repository operations for user, location, and reminder operations used by handlers.
   - [x] Add invocation-scoped YDB driver and query-session-pool bootstrap.
   - [x] Add initial YDB schema for users, one primary location, preferences, and reminder jobs.
   - [x] Migrate city lookup and reminder scheduling/delivery paths.\n   - [ ] Verify all YQL against a live YDB database.
3. [x] Implement YDB repository operations and add table/index creation instructions.
   - [x] Add initial schema SQL and due-job index definition.
4. [x] Add bounded timer handler, deterministic job IDs, claim tokens, five-attempt retry policy, and duplicate-delivery caveat. Live concurrency verification remains open.
5. [x] Replace PostgreSQL city import/search with Open-Meteo Geocoding and a YDB lookup cache.
6. [x] Document function entry points, runtime variables, schema setup, timer trigger, and webhook activation order.
7. [ ] Confirm latest CI is green, then run live YDB integration and Telegram smoke tests before considering any changes to `main`.

## Important constraints and open checks

- Cloud Functions are stateless and can be invoked concurrently. Every invocation must tolerate retries and concurrent execution.
- The webhook handler must validate the configured secret token. It currently returns 503 if `WEBHOOK_SECRET` is absent and 403 for an invalid/missing request header.
- A timer-triggered function must have a bounded execution time and a batch limit.
- Telegram message delivery and a database write cannot be made one atomic transaction. A crash between sending and recording success can still produce a duplicate; the design should minimize and document this.
- Confirm current Yandex Cloud runtime, trigger limits, YDB pricing/free allowances, region, and network access before deployment. Do not promise that the service will remain free.
- Keep `main` intact until the serverless branch passes tests and a real Telegram smoke test.

## Deliberately not included

No Kubernetes, Docker Compose in production, Redis, PostgreSQL server, continuously running worker, or separate VPS.


## Current deployment checklist

1. Create a YDB Serverless database and note its endpoint and database path.
2. Execute all CREATE TABLE and CREATE INDEX statements from docs/ydb-schema.sql in the YDB query editor, one statement at a time.
3. Create a Python 3.12 Cloud Function for Telegram with entry point app.serverless.webhook.handler; upload repository source and install root requirements.txt.
4. Configure BOT_TOKEN, WEBHOOK_SECRET, YDB_ENDPOINT, and YDB_DATABASE. Use a newly rotated Telegram bot token.
5. Create a second Python 3.12 Cloud Function with entry point app.scheduler.worker.timer_handler and the same runtime variables.
6. Attach a timer trigger to the second function. Each invocation processes at most 25 jobs; monitor duration and failures.
7. Test YDB read/write operations, Telegram /start, city selection, GPS selection, language/reminder settings, and one test notification.
8. Only after those checks, set Telegram webhook URL and matching secret token.

The code and CI cannot create Yandex Cloud resources or prove live database schema/permissions. Those final integration checks must be performed in the cloud account; until then this branch is prepared but not certified production-ready.
