#!/usr/bin/env bash
# Importe dans n8n le bot Telegram (depuis .env) et le workflow, puis l'active.
set -euo pipefail
cd "$(dirname "$0")/.."
env_get() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'; }
export TELEGRAM_BOT_TOKEN="$(env_get TELEGRAM_BOT_TOKEN)" TELEGRAM_CHAT_ID="$(env_get TELEGRAM_CHAT_ID)"
N8N_PUBLIC_URL="$(env_get N8N_PUBLIC_URL)"

if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
  echo "❌ Renseigne TELEGRAM_BOT_TOKEN et TELEGRAM_CHAT_ID dans .env"; exit 1
fi

CRED=n8n/.telegram-credential.json
trap 'rm -f "$CRED"' EXIT
python3 - "$CRED" <<'EOF'
import json, os, sys
json.dump([{"id": "aishortsTelegram1", "name": "Telegram Bot (AI Shorts)", "type": "telegramApi",
            "data": {"accessToken": os.environ["TELEGRAM_BOT_TOKEN"], "baseUrl": "https://api.telegram.org"}}],
          open(sys.argv[1], "w"))
EOF

docker compose exec -T n8n n8n import:credentials --input=/import/.telegram-credential.json
docker compose exec -T n8n n8n import:workflow --input=/import/ai-shorts-workflow.json
docker compose exec -T n8n n8n publish:workflow --id=aishortsPipeline1
docker compose restart n8n
echo "✅ Workflow importé et activé. Ouvre n8n : ${N8N_PUBLIC_URL:-http://localhost:5678/}"
