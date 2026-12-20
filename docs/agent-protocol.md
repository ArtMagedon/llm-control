# Протокол взаимодействия Windows Agent

## Подключение

Agent самостоятельно устанавливает исходящее WSS-соединение с адресом:

    wss://llm.mikosmart.opik.net/agent/ws

Аутентификация выполняется заголовком:

    Authorization: Bearer <AGENT_TOKEN>

Секрет `AGENT_TOKEN` должен содержать не менее 32 символов. Не используйте для него значение пользовательского API-токена: это отдельный секрет для связи Agent с сервером. При первом подключении Backend сверяет `node_id` из сообщения `hello` со значением `COMPUTE_NODE_ID`.

В production задайте для Agent HTTPS-адрес сервера. Agent формирует WSS-адрес при схеме `https` и незашифрованный WS-адрес при схеме `http`. Приложение само по себе не запрещает использование WS, поэтому за пределами локальной разработки необходимо использовать HTTPS/WSS.

## Команды от сервера к Agent

Сервер отправляет команду с уникальным идентификатором запроса:

    {
      "type": "command",
      "request_id": "uuid",
      "command": "ollama.tags",
      "payload": {}
    }

Отмена выполняющейся команды:

    {
      "type": "cancel",
      "request_id": "uuid"
    }

Идентификатор `request_id` связывает ответ Agent с исходным запросом. Благодаря этому в одном WebSocket-соединении могут одновременно обрабатываться несколько команд.

## Сообщения от Agent к серверу

При подключении Agent сначала отправляет сообщение `hello`. Затем с заданным интервалом отправляет сообщения `heartbeat`. Их поле `data` содержит снимок состояния:

    {
      "type": "hello",
      "data": {
        "node_id": "main-pc",
        "agent_version": "0.1.0",
        "hardware": {},
        "ollama": {"version": "…"},
        "models": [],
        "loaded_models": [],
        "ollama_available": true
      }
    }

Периодическое сообщение `heartbeat` использует ту же структуру данных.

Ответ на команду без потоковой передачи:

    {
      "type": "result",
      "request_id": "uuid",
      "ok": true,
      "data": {}
    }

Потоковый ответ передаётся фрагментами:

    {
      "type": "stream_chunk",
      "request_id": "uuid",
      "data": {}
    }

После последнего фрагмента отправляется:

    {
      "type": "stream_end",
      "request_id": "uuid"
    }

При ошибке Agent возвращает `result` с `ok: false` либо отправляет `stream_error`, а затем `stream_end`. Backend сопоставляет все ответы с исходным запросом по `request_id`.

## Поддерживаемые команды

Agent принимает только команды из фиксированного списка:

- `system.snapshot`
- `ollama.tags`
- `ollama.ps`
- `ollama.activate`
- `ollama.unload`
- `ollama.delete`
- `ollama.show`
- `ollama.chat`
- `hf.list_files`
- `model.import.url`
- `model.import.local`
- `model.import.transfer`
- `fs.list`

Произвольное выполнение команд оболочки или PowerShell через протокол не предоставляется.

## Эксплуатация и безопасность

Ollama должна оставаться доступной только через локальный адрес Windows-ПК. Явно задайте разрешённые каталоги импорта в `LLM_AGENT_ALLOWED_ROOTS`. Секрет Agent храните в локальном файле `.env`; ограничьте доступ к этому файлу учётной записью Windows, под которой запускается Agent. На сервере задайте то же значение `AGENT_TOKEN` в `deploy/.env`.
