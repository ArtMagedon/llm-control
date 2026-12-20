$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git не найден. Обновите репозиторий вручную и повторите запуск."
}
git pull --ff-only
if ($LASTEXITCODE -ne 0) {
    throw "Не удалось обновить репозиторий."
}

docker compose up -d --build
if ($LASTEXITCODE -ne 0) {
    throw "Не удалось пересобрать и запустить LLM Control."
}

Write-Host "LLM Control обновлён." -ForegroundColor Green
