$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git was not found. Update the repository manually and run this script again."
}
git pull --ff-only
if ($LASTEXITCODE -ne 0) {
    throw "Failed to update the repository."
}

docker compose up -d --build
if ($LASTEXITCODE -ne 0) {
    throw "Failed to rebuild and start LLM Control."
}

Write-Host "LLM Control has been updated." -ForegroundColor Green
