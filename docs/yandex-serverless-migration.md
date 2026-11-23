# Catch The Sun: Yandex Cloud deployment

## Runtime architecture

- **Always-on VM:** runs `docker compose` and `python -m app.main`. This is the only Telegram `getUpdates` long-polling consumer. Both incoming updates and replies go through `tg.pixelplus.ru`.
- **Yandex Cloud Timer Function:** runs `app.scheduler.worker.timer_handler` every minute. It only plans and delivers scheduled sunrise/sunset reminders. It must never call `getUpdates`.
- **YDB Serverless:** persistent user, location, reminder-preference and delivery-job storage.

The Telegram webhook was deleted for this bot. Do not call `setWebhook` again. Do not run two polling processes at once: Telegram permits only one active `getUpdates` consumer per bot token.

## 1. VM setup for continuous polling

1. Create an always-on Yandex Compute Cloud VM in a region with outbound access to `tg.pixelplus.ru` and the YDB endpoint.
2. Attach a service account that has the required YDB permissions (at least the role already used by the working Cloud Function).
3. Install Docker Engine and the Docker Compose plugin.
4. Clone `pixelpromo/sunsetz.ru`, then check out `feat/yandex-serverless`.
5. Copy `.env.example` to `.env` and set:
   - `BOT_TOKEN`
   - `TG_PROXY_KEY`
   - `YDB_ENDPOINT`
   - `YDB_DATABASE`
   - any YDB credential variables required by the VM's service-account authentication method.
6. Protect the file: `chmod 600 .env`.
7. Start the long-polling process: `docker compose up -d --build`.
8. Verify startup: `docker compose logs -f bot`. It should log `Starting continuous Pixelplus polling as @...` and stay running.

The Compose service has `restart: unless-stopped`; it will be restarted by Docker after a process or VM restart. Do not start a second copy of this container.

## 2. Keep the existing timer for reminders

The existing timer trigger `catchthesun-polling-every-minute` can remain. It targets the existing function `catchthesun-webhook`, whose published version must have entry point `app.scheduler.worker.timer_handler`.

Publish a new version of that existing Cloud Function from the current branch before starting the VM poller. The updated timer handler is reminder-only: it calls the YDB planner and sends due reminders through `tg.pixelplus.ru`; it does not call `getUpdates`. Keep `BOT_TOKEN`, `TG_PROXY_KEY`, `YDB_ENDPOINT`, `YDB_DATABASE`, and YDB service-account permissions configured on the function.

Do not delete the timer trigger: it is still responsible for reminders. Do not change its schedule just to make chat replies faster.

## 3. Telegram gateway

The gateway endpoint is `http://tg.pixelplus.ru/sendMessage.php`. The custom aiogram session sends both `getUpdates` and outgoing Bot API methods to this endpoint. Long polling requests wait up to 20 seconds at the gateway, but the process remains connected between updates, so replies no longer wait for the one-minute Cloud Timer schedule.

The gateway supports JSON Bot API methods only; file uploads/downloads are not supported. Its HTTP transport is unencrypted, so the bot token and gateway key are sent in HTTP headers without TLS. Keep the VM private, restrict SSH access, do not expose the bot process as a public HTTP service, and protect `.env` with restrictive permissions.

## 4. Rollout order (important)

1. Push the updated code and wait for CI to pass.
2. Build/publish a new version of the existing `catchthesun-webhook` function with entry point `app.scheduler.worker.timer_handler`, timeout 60 seconds, and its existing environment variables. This changes the timer to reminder-only.
3. Confirm the existing one-minute trigger remains Active.
4. Only then start the VM container with `docker compose up -d --build`. This avoids two concurrent polling consumers.
5. Send `/start` to the bot. Replies should arrive as soon as the gateway returns the update, not on the next minute tick.
6. Test a reminder and verify the timer still delivers it.

## 5. Operations

- View bot output: `docker compose logs -f --tail=100 bot`.
- Restart bot: `docker compose restart bot`.
- Deploy new code: `git pull` then `docker compose up -d --build`.
- Stop bot: `docker compose down`.
- Never run more than one bot container for this token.

YDB access from the VM must be verified during deployment. If the VM's service-account credentials are not automatically discovered by the installed YDB SDK, configure the supported YDB credential mechanism for that VM rather than copying Cloud Function-only environment settings blindly.
