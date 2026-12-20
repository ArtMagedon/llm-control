param(
    [Parameter(Mandatory = $true)]
    [string]$NginxServerIP,

    [string]$UvicornProxyPeerIP,

    [ValidateRange(1, 65535)]
    [int]$Port = 8081
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function ConvertTo-IPv4Address {
    param([string]$Value, [string]$Label)

    $parsed = $null
    if (-not [System.Net.IPAddress]::TryParse($Value, [ref]$parsed)) {
        throw "$Label должен быть IPv4-адресом."
    }
    if ($parsed.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
        throw "$Label должен быть IPv4-адресом."
    }
    return $parsed.IPAddressToString
}

$NginxServerIP = ConvertTo-IPv4Address -Value $NginxServerIP -Label "NginxServerIP"
if ([string]::IsNullOrWhiteSpace($UvicornProxyPeerIP)) {
    $UvicornProxyPeerIP = $NginxServerIP
} else {
    $UvicornProxyPeerIP = ConvertTo-IPv4Address -Value $UvicornProxyPeerIP -Label "UvicornProxyPeerIP"
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Запустите PowerShell от имени администратора."
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $repoRoot
$envPath = Join-Path $repoRoot ".env"

if (-not (Test-Path $envPath)) {
    throw "Файл .env не найден. Сначала запустите .\scripts\start.ps1, чтобы создать конфигурацию."
}

function Set-EnvSetting {
    param(
        [string[]]$Lines,
        [string]$Name,
        [string]$Value
    )

    $result = New-Object System.Collections.Generic.List[string]
    $found = $false
    $pattern = "^\s*" + [regex]::Escape($Name) + "="
    foreach ($line in $Lines) {
        if ($line -match $pattern) {
            if (-not $found) {
                $result.Add("$Name=$Value")
                $found = $true
            }
        } else {
            $result.Add($line)
        }
    }
    if (-not $found) {
        $result.Add("$Name=$Value")
    }
    return $result.ToArray()
}

$lines = @(Get-Content -Path $envPath)
$lines = Set-EnvSetting -Lines $lines -Name "FORWARDED_ALLOW_IPS" -Value $UvicornProxyPeerIP
$lines = Set-EnvSetting -Lines $lines -Name "COOKIE_SECURE" -Value "true"
Set-Content -Path $envPath -Value $lines -Encoding ASCII

$ruleName = "LLM Control - Nginx reverse proxy"
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule

$ruleParameters = @{
    DisplayName = $ruleName
    Description = "Allow the configured Nginx reverse proxy to reach LLM Control only."
    Direction = "Inbound"
    Action = "Allow"
    Protocol = "TCP"
    LocalPort = $Port
    RemoteAddress = $NginxServerIP
    Profile = "Private"
}
New-NetFirewallRule @ruleParameters | Out-Null

docker compose up -d
if ($LASTEXITCODE -ne 0) {
    throw "Не удалось перезапустить LLM Control. Проверьте docker compose logs."
}

Write-Host "Правило Windows Defender Firewall создано:" -ForegroundColor Green
Write-Host "  TCP/$Port, источник $NginxServerIP, профиль Private"
Write-Host "Uvicorn будет доверять proxy headers от: $UvicornProxyPeerIP"
if ($UvicornProxyPeerIP -ne $NginxServerIP) {
    Write-Warning "Для Uvicorn задан IP Docker/Windows proxy peer, отличный от LAN-IP Nginx. Проверьте адрес фактического TCP-клиента в логах контейнера."
}
Write-Host "LLM Control перезапущен с обновлённым .env."
