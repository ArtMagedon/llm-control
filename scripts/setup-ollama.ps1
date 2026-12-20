$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$variable = [Environment]::GetEnvironmentVariable("OLLAMA_HOST", "User")
if ($variable -ne "0.0.0.0:11434") {
    [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:11434", "User")
}

Write-Host "Параметр OLLAMA_HOST установлен для текущего пользователя." -ForegroundColor Green
Write-Host ""
Write-Host "Полностью закройте Ollama через значок в системном трее и снова запустите приложение из меню Пуск."
Write-Host "После перезапуска проверьте локальный API командой:"
Write-Host "  Invoke-RestMethod http://127.0.0.1:11434/api/version"
Write-Host ""
Write-Warning "OLLAMA_HOST=0.0.0.0 открывает API на сетевых интерфейсах. API Ollama не использует токены LLM Control. Не публикуйте порт 11434 в Интернет и ограничьте входящие подключения правилами Windows Defender Firewall."
