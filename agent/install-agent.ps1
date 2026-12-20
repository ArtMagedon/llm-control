$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env. Edit it and set LLM_AGENT_TOKEN and allowed import roots."
    notepad ".env"
}

if (-not (Test-Path ".venv")) {
    py -3.12 -m venv .venv
}
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\pip.exe" install -r requirements.txt

$TaskArgument = '-NoProfile -ExecutionPolicy Bypass -File "' + $Root + '\run-agent.ps1"'
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $TaskArgument
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "LLM Control Agent" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Write-Host "LLM Control Agent scheduled task installed. It starts when this user logs on."
