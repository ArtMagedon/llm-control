# Подключение OpenCode

Gateway реализует OpenAI Chat Completions API по адресу:

    https://llm.mikosmart.opik.net/v1

Создайте API-токен в LLM Control → **API Tokens**. Полное значение токена отображается только один раз.

## Актуальный формат конфигурации OpenCode

В текущем формате OpenCode используется карта провайдеров верхнего уровня `providers` и встроенный runtime для OpenAI-совместимых API. Добавьте следующую конфигурацию в `opencode.json` или `opencode.jsonc`:

    {
      "$schema": "https://opencode.ai/config.json",
      "providers": {
        "miko-llm": {
          "name": "Miko LLM Control",
          "env": ["LLM_CONTROL_API_KEY"],
          "package": "@opencode/ai/providers/openai-compatible",
          "settings": {
            "baseURL": "https://llm.mikosmart.opik.net/v1",
            "headerTimeout": 60000,
            "chunkTimeout": 1800000
          },
          "discovery": {
            "format": "openai"
          }
        }
      }
    }

Перед запуском OpenCode задайте переменную окружения `LLM_CONTROL_API_KEY` со значением токена, созданного в веб-интерфейсе.

Linux/macOS:

    export LLM_CONTROL_API_KEY='sk-your-token'
    opencode

Windows PowerShell:

    $env:LLM_CONTROL_API_KEY = "sk-your-token"
    opencode

Для настольного приложения переменная окружения должна быть доступна процессу до его запуска. В качестве альтернативы используйте встроенное подключение пользовательского провайдера в OpenCode и укажите там токен.

Время `headerTimeout` и `chunkTimeout` задаётся в миллисекундах. Значение `chunkTimeout` в примере — 30 минут; оно согласовано с максимальным временем длительной операции Backend и тайм-аутами Nginx. Если запросы прерываются из-за ожидания фрагментов ответа, проверьте настройки тайм-аутов OpenCode и серверной стороны.

Gateway возвращает в `GET /v1/models` только активную модель. В OpenCode выберите обнаруженную модель с префиксом провайдера, например:

    miko-llm/<model-id-from-v1-models>

Идентификатор модели должен точно совпадать с тегом Ollama. При переключении активной модели в LLM Control меняется результат `/v1/models`; OpenCode периодически обновляет список моделей пользовательского провайдера. Перезапустите OpenCode или обновите список моделей, если приложение продолжает показывать предыдущую модель.

## Проверка подключения

Получите список доступных моделей:

    curl https://llm.mikosmart.opik.net/v1/models \
      -H "Authorization: Bearer $LLM_CONTROL_API_KEY"

Затем отправьте тестовый запрос чата:

    curl https://llm.mikosmart.opik.net/v1/chat/completions \
      -H "Authorization: Bearer $LLM_CONTROL_API_KEY" \
      -H "Content-Type: application/json" \
      -d '{
        "model": "active",
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "stream": true
      }'

В ответ должен прийти поток SSE, завершающийся строкой `data: [DONE]`. В Windows PowerShell используйте `curl.exe`, чтобы не вызвать одноимённый псевдоним PowerShell.

## Примечания

- В качестве базового адреса указывайте путь Gateway `/v1`, а не корень домена.
- Не помещайте API-токен в репозиторий или общий файл конфигурации.
- Gateway принимает запросы только к активной модели. Запрос к другой модели возвращает HTTP 409.
- Если вычислительный ПК выключен, API возвращает HTTP 503, но веб-интерфейс остаётся доступным.
- Вызовы инструментов передаются в Ollama через `/api/chat` с использованием формата OpenAI `tools` и `tool_calls`. Для работы этой функции выбранная модель должна поддерживать вызов инструментов.
