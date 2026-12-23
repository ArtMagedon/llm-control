$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI not found. Install and start Docker Desktop."
}
docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "The 'docker compose' command is unavailable. Update Docker Desktop."
}

if (-not (Test-Path ".env")) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 36
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $password = [Convert]::ToBase64String($bytes).TrimEnd("=").Replace("+", "-").Replace("/", "_")

    $envContent = @"
ADMIN_USERNAME=admin
ADMIN_PASSWORD=$password
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_TIMEOUT_SECONDS=30
GENERATION_TIMEOUT_SECONDS=1800
DATABASE_PATH=/data/llm-control.db
UPLOADS_PATH=/data/uploads
MAX_UPLOAD_BYTES=21474836480
DEFAULT_CONTEXT_SIZE=8192
FORWARDED_ALLOW_IPS=127.0.0.1
COOKIE_SECURE=false
"@
    Set-Content -Path ".env" -Value $envContent -Encoding ASCII
    Write-Host "Created .env. Administrator password (save it):" -ForegroundColor Yellow
    Write-Host $password -ForegroundColor Yellow
}

if (Select-String -Path ".env" -Pattern "^ADMIN_PASSWORD=CHANGE-ME" -Quiet) {
    throw "The example ADMIN_PASSWORD is still set in .env. Replace it with a long, random password."
}

docker compose up -d --build
if ($LASTEXITCODE -ne 0) {
    throw "Failed to start LLM Control."
}

Write-Host ""
Write-Host "LLM Control is running: http://localhost:8081" -ForegroundColor Green
$lanAddresses = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notmatch "^(127|169\.254)\." } |
    Select-Object -ExpandProperty IPAddress -Unique
foreach ($address in $lanAddresses) {
    Write-Host "Local network access: http://${address}:8081"
}
Write-Host "Administrator login: the ADMIN_USERNAME value in .env"
Write-Host "View logs: docker compose logs -f"
Write-Host "Stop the application: .\scripts\stop.ps1"

try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 3
    Write-Host "Ollama is available on Windows localhost." -ForegroundColor Green
} catch {
    Write-Warning "Ollama is not responding on localhost:11434. To allow the container to connect, set OLLAMA_HOST=0.0.0.0:11434 and restart Ollama (see docs/windows-local-setup.md)."
}
