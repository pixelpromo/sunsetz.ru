# Yandex Cloud serverless migration

Status: implementation plan for `feat/yandex-serverless`. The existing `main` branch remains unchanged.

## Goal

Run Catch The Sun without a permanently running process or a managed PostgreSQL/Redis pair. Keep the existing product behavior where practical: Telegram updates, one saved location per user, local sunrise/sunset calculations, and independent reminder settings.

## Target shape

- **Telegram webhook -> Yandex Cloud Function:** one invocation handles one Telegram update. No long-running polling loop.
- **YDB Serverless:** persistent user, location, reminder-preference, and delivery-state storage. Do not use SQLite or files in the function's writable filesystem as persistent storage.
- **Timer trigger -> reminder function:** invoke on a short fixed interval; the function finds due reminders, claims them safely, sends Telegram messages, and records outcomes. No always-on worker.
- **Astral:** retain local astronomical calculations; no sunrise/sunset API is needed.
- **City selection:** keep GPS as a first-class path. Decide the city-search data source separately; do not require a PostgreSQL GeoNames import as part of function startup.
- **Secrets:** store the rotated Telegram bot token and YDB connection settings in Yandex Cloud secrets/environment configuration. Never commit secrets.

## Migration sequence

1. Add a serverless entry point and webhook request/response tests without changing the existing polling entry point.
2. Introduce a small storage interface for the user, location, and reminder operations used by handlers.
3. Implement that interface with YDB and add table/index creation instructions.
4. Adapt reminder planning/delivery to bounded function invocations and safe job claiming; make retries and duplicate-delivery behavior explicit.
5. Replace PostgreSQL-only city import/search assumptions with the chosen city lookup strategy.
6. Add deployment configuration and a concise Yandex Cloud setup guide.
7. Run the test suite and review the diff before considering any changes to `main`.

## Important constraints and open checks

- Cloud Functions are stateless and can be invoked concurrently. Every invocation must tolerate retries and concurrent execution.
- Telegram webhook responses must be fast and must validate the configured webhook secret token.
- A timer-triggered function must have a bounded execution time and a batch limit.
- Telegram message delivery and a database write cannot be made one atomic transaction. A crash between sending and recording success can still produce a duplicate; the design should minimize and document this.
- Confirm current Yandex Cloud function runtime, trigger limits, YDB pricing/free allowances, region, and network access before deployment. Do not promise that the service will remain free.
- Keep `main` intact until the serverless branch passes tests and a real Telegram smoke test.

## Deliberately not included

No Kubernetes, Docker Compose in production, Redis, PostgreSQL server, continuously running worker, or separate VPS.
