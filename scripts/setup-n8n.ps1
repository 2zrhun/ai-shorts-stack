# Importe dans n8n le bot Telegram (depuis .env) et le workflow, puis l'active. (Windows / PowerShell)
# Usage :  powershell -ExecutionPolicy Bypass -File scripts\setup-n8n.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Get-EnvValue($name) {
    $line = Get-Content .env | Where-Object { $_ -match "^$name=" } | Select-Object -Last 1
    if (-not $line) { return "" }
    return ($line -replace "^$name=", "").Trim('"')
}

$token = Get-EnvValue "TELEGRAM_BOT_TOKEN"
$chat = Get-EnvValue "TELEGRAM_CHAT_ID"
$url = Get-EnvValue "N8N_PUBLIC_URL"
if (-not $token -or -not $chat) { Write-Host "Renseigne TELEGRAM_BOT_TOKEN et TELEGRAM_CHAT_ID dans .env"; exit 1 }

$cred = "n8n\.telegram-credential.json"
$json = ConvertTo-Json -Depth 5 -Compress @(@{
    id = "aishortsTelegram1"; name = "Telegram Bot (AI Shorts)"; type = "telegramApi"
    data = @{ accessToken = $token; baseUrl = "https://api.telegram.org" }
})
[System.IO.File]::WriteAllText((Join-Path (Get-Location) $cred), "[$($json.TrimStart('[').TrimEnd(']'))]")
try {
    docker compose exec -T n8n n8n import:credentials --input=/import/.telegram-credential.json
    docker compose exec -T n8n n8n import:workflow --input=/import/ai-shorts-workflow.json
    docker compose exec -T n8n n8n publish:workflow --id=aishortsPipeline1
    docker compose restart n8n
} finally {
    Remove-Item $cred -ErrorAction SilentlyContinue
}
Write-Host "Workflow importé et activé. Ouvre n8n : $url"
