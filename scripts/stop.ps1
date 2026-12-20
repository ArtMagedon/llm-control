$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

docker compose down
if ($LASTEXITCODE -ne 0) {
    throw "Не удалось остановить LLM Control."
}

Write-Host "Контейнер остановлен. Данные в томе llm_control_data сохранены." -ForegroundColor Green
