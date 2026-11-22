# Catch The Sun — Cloudflare Worker MVP

This is a minimal Telegram webhook bot using Cloudflare Workers and D1. It does not use Yandex, Python, aiogram, or a paid server.

## Features
- `/start`
- Save a location from Telegram GPS or search by city
- Sunrise/sunset for today and tomorrow
- Sunrise/sunset reminders, default 30 minutes before each event
- Toggle reminders with `/sunrise_on`, `/sunrise_off`, `/sunset_on`, `/sunset_off`
- Minute Cron Trigger for reminders

## Cloudflare setup
1. Create a D1 database named `catch-the-sun` in Cloudflare Dashboard.
2. Copy its database ID into `wrangler.toml` (replace `REPLACE_WITH_D1_DATABASE_ID`).
3. In D1, execute the contents of `schema.sql`.
4. In Workers & Pages, create a Worker from this folder/repository subdirectory. Root directory: `cloudflare-worker`; build command: leave empty; deploy command: `npx wrangler deploy`.
5. Add Worker secrets `BOT_TOKEN` and `WEBHOOK_SECRET`.
6. Deploy. The Worker URL will be `https://catch-the-sun.<your-subdomain>.workers.dev`.
7. Register the Telegram webhook (replace values):
   `curl -X POST "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" -d "url=https://catch-the-sun.<your-subdomain>.workers.dev/telegram" -d "secret_token=<WEBHOOK_SECRET>"`

## Important
The webhook secret is checked on every Telegram update. Never commit the bot token or webhook secret. Sunrise/sunset UTC times are cached in D1 per user and local date. The scheduled trigger runs every minute.
