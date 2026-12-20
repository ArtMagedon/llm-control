
# Подключение OpenCode

LLM Control предоставляет OpenAI-совместимый Chat Completions API. Ollama остаётся на Windows-ПК, а OpenCode может работать на самом ПК или на другом устройстве в локальной сети.

Базовый адрес:

~~~text
http://<IP-АДРЕС-WINDOWS-ПК>:8081/v1
~~~

Для запуска OpenCode на том же Windows-ПК можно использовать http://127.0.0.1:8081/v1.

Базовый адрес можно использовать напрямую по LAN. Если установлен модуль Nginx → Windows, вместо LAN-адреса Windows-ПК используйте публичный HTTPS-адрес reverse proxy, например `https://llm.mikosmart.opik.net/v1`. API-токен создаётся в той же панели LLM Control.

## 1. Создать API-токен

Откройте LLM Control → **API tokens** → **Create API token**. Скопируйте полное значение: после закрытия диалога оно больше не показывается. Токен можно ограничить сроком действия, временно отключить или отозвать.

## 2. Настроить провайдера OpenCode

В текущем формате конфигурации OpenCode добавьте провайдера в opencode.json или opencode.jsonc. Замените IP-адрес Windows-ПК на свой:

~~~json
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "llm-control": {
      "name": "LLM Control",
      "env": ["LLM_CONTROL_API_KEY"],
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "http://192.168.1.11:8081/v1",
        "headerTimeout": 60000,
        "chunkTimeout": 1800000
      },
      "discovery": {
        "format": "openai"
      }
    }
  }
}
~~~

Перед запуском OpenCode задайте переменную окружения с API-токеном.

Windows PowerShell:

~~~powershell
$env:LLM_CONTROL_API_KEY = "sk-your-token"
opencode
~~~

Linux:

~~~bash
export LLM_CONTROL_API_KEY='sk-your-token'
opencode
~~~

Переменная окружения должна быть доступна процессу OpenCode до его запуска. Для настольного приложения запускайте его из окружения, где переменная уже установлена, либо используйте предусмотренный OpenCode способ хранения секрета.

## 3. Выбрать модель

Gateway возвращает в GET /v1/models только активную модель. Сначала выберите и активируйте модель в LLM Control → **Models**, затем обновите список моделей в OpenCode.

OpenCode может отображать модель с префиксом имени провайдера, например:

~~~text
llm-control/qwen3:8b
~~~

Идентификатор после имени провайдера должен совпадать с тегом модели Ollama, возвращаемым через GET /v1/models.

## 4. Проверить подключение

PowerShell:

~~~powershell
$headers = @{ Authorization = "Bearer $env:LLM_CONTROL_API_KEY" }
Invoke-RestMethod -Uri "http://192.168.1.11:8081/v1/models" -Headers $headers
~~~

Проверка потокового чата через curl.exe:

~~~powershell
$payload = @{
  model = "active"
  messages = @(@{ role = "user"; content = "Reply with OK" })
  stream = $true
} | ConvertTo-Json -Depth 10 -Compress

curl.exe "http://192.168.1.11:8081/v1/chat/completions" `
  -H "Authorization: Bearer $env:LLM_CONTROL_API_KEY" `
  -H "Content-Type: application/json" `
  --data-binary $payload
~~~

Запрос должен вернуть поток SSE, который завершается строкой data: [DONE].

## Ограничения

- Использовать можно только выбранную активную модель. Запрос к другой модели возвращает HTTP 409.
- Если Ollama недоступна на Windows-хосте, Gateway возвращает HTTP 503.
- Для потоковых ответов используется SSE; увеличьте chunkTimeout, если клиент обрывает длительное ожидание фрагментов.
- Передача tool calls зависит от поддержки инструментов конкретной моделью Ollama.
- Не публикуйте API Gateway в Интернет без TLS, надлежащей аутентификации и дополнительных сетевых ограничений.
