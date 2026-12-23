$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$variable = [Environment]::GetEnvironmentVariable("OLLAMA_HOST", "User")
if ($variable -ne "0.0.0.0:11434") {
    [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:11434", "User")
}

Write-Host "The OLLAMA_HOST parameter has been set for the current user." -ForegroundColor Green
Write-Host ""
Write-Host "Completely close Ollama via the icon in the system tray and launch the application again from the Start menu."
Write-Host "After restarting, check the local API using the following command:"
Write-Host "  Invoke-RestMethod http://127.0.0.1:11434/api/version"
Write-Host ""
Write-Warning "OLLAMA_HOST=0.0.0.0 opens the API on network interfaces. The Ollama API does not use LLM Control tokens. Do not publish port 11434 to the Internet and limit incoming connections with Windows Defender Firewall rules."
