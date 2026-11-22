#!/usr/bin/env bash
# Deploy Catch The Sun webhook and reminder worker to Yandex Cloud Functions.
# Run from the repository root on feat/yandex-serverless after rotating the Telegram token.
set -Eeuo pipefail

FOLDER_ID="b1gce1m5t6d5vudoaomg"
SA_ID="ajellh5lhbg4qirrs7eq"
YDB_ENDPOINT="grpcs://ydb.serverless.yandexcloud.net:2135"
YDB_DATABASE="/ru-central1/b1gc7tgdccv7aq7v2n4u/etnv6hgogu44q0me6g9a"
WEBHOOK_NAME="catchthesun-webhook"
WORKER_NAME="catchthesun-reminder-worker"
TIMER_NAME="catchthesun-reminder-every-minute"

command -v yc >/dev/null || { echo "yc CLI is required"; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required"; exit 1; }
command -v zip >/dev/null || { echo "zip is required"; exit 1; }
[[ -f requirements.txt && -d app ]] || { echo "Run this from the repository root"; exit 1; }

echo "Checking Yandex Cloud identity and folder..."
yc iam create-token >/dev/null
yc config set folder-id "$FOLDER_ID" >/dev/null

read -r -s -p "Paste the freshly rotated Telegram bot token (input hidden): " BOT_TOKEN
echo
[[ -n "$BOT_TOKEN" ]] || { echo "BOT_TOKEN is required"; exit 1; }
read -r -s -p "Create a webhook secret (leave blank to generate one): " WEBHOOK_SECRET
echo
if [[ -z "$WEBHOOK_SECRET" ]]; then
  WEBHOOK_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(40))')"
fi
if [[ ! "$WEBHOOK_SECRET" =~ ^[A-Za-z0-9_-]{1,256}$ ]]; then
  echo "WEBHOOK_SECRET must contain only A-Z, a-z, 0-9, _ or - and be at most 256 chars"
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
PACKAGE="$TMP_DIR/package"
mkdir -p "$PACKAGE"
cp -R app "$PACKAGE/app"
cp requirements.txt "$PACKAGE/requirements.txt"
(
  cd "$PACKAGE"
  zip -qr "$TMP_DIR/catchthesun.zip" .
)

ensure_function() {
  local name="$1"
  if ! yc serverless function get --name "$name" >/dev/null 2>&1; then
    yc serverless function create --name "$name" --description "Catch The Sun managed function"
  fi
  yc serverless function get --name "$name" --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])'
}

WEBHOOK_ID="$(ensure_function "$WEBHOOK_NAME")"
WORKER_ID="$(ensure_function "$WORKER_NAME")"

# Pass the same runtime configuration to both functions. Keep secrets out of logs.
ENV_ARGS=(
  --environment "BOT_TOKEN=$BOT_TOKEN"
  --environment "WEBHOOK_SECRET=$WEBHOOK_SECRET"
  --environment "YDB_ENDPOINT=$YDB_ENDPOINT"
  --environment "YDB_DATABASE=$YDB_DATABASE"
  --environment "YDB_METADATA_CREDENTIALS=1"
  --environment "APP_ENV=production"
  --environment "LOG_LEVEL=INFO"
)

echo "Publishing webhook function version..."
yc serverless function version create \
  --function-id "$WEBHOOK_ID" --runtime python312 \
  --entrypoint app.serverless.webhook.handler --memory 512m \
  --execution-timeout 30s --service-account-id "$SA_ID" \
  "${ENV_ARGS[@]}" \
  --source-path "$TMP_DIR/catchthesun.zip"

echo "Publishing reminder worker function version..."
yc serverless function version create \
  --function-id "$WORKER_ID" --runtime python312 \
  --entrypoint app.scheduler.worker.timer_handler --memory 512m \
  --execution-timeout 60s --service-account-id "$SA_ID" \
  "${ENV_ARGS[@]}" --source-path "$TMP_DIR/catchthesun.zip"
echo "Creating one-minute timer trigger if absent..."
if ! yc serverless trigger get --name "$TIMER_NAME" >/dev/null 2>&1; then
  yc serverless trigger create timer --name "$TIMER_NAME" \
    --cron-expression '0/1 * * * ? *' \
    --invoke-function-id "$WORKER_ID" \
    --invoke-function-service-account-id "$SA_ID"
else
  echo "Timer trigger already exists; leaving it unchanged."
fi

echo
echo "Deployment versions published."
echo "Webhook function ID: $WEBHOOK_ID"
echo "Worker function ID:  $WORKER_ID"
SECRET_FILE="$HOME/.catchthesun-webhook-secret"
printf "%s" "$WEBHOOK_SECRET" > "$SECRET_FILE"
chmod 600 "$SECRET_FILE"
echo "Webhook secret saved locally to $SECRET_FILE (not displayed)."
echo
echo "IMPORTANT: Telegram webhook has NOT been enabled. First test both functions and YDB."
