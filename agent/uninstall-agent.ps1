$ErrorActionPreference = "Stop"
Stop-ScheduledTask -TaskName "LLM Control Agent" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "LLM Control Agent" -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "LLM Control Agent scheduled task removed. The .env file and staging files were not deleted."
