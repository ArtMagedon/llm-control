$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

docker compose down
if ($LASTEXITCODE -ne 0) {
    throw "Failed to stop LLM Control."
}

Write-Host "The container has been stopped. Data in the llm_control_data volume has been preserved." -ForegroundColor Green
