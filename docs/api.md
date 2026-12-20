
# Справочник API

Панель использует браузерную сессию администратора. Маршруты /v1 требуют заголовок:

~~~http
Authorization: Bearer <API_TOKEN>
~~~

## OpenAI-совместимый API

### GET /v1/models

Возвращает список моделей в формате OpenAI. Если в панели не выбрана активная модель, список пустой.

### GET /v1/models/{id}

Возвращает метаданные активной модели. Для любого другого идентификатора — HTTP 404.

### POST /v1/chat/completions

Поддерживаемые поля:

- model — ID активной модели либо псевдоним active или default;
- messages — массив сообщений Chat Completions;
- stream — потоковая передача ответа через SSE;
- temperature, top_p, top_k, max_tokens, max_completion_tokens, seed, stop — параметры генерации;
- tools — определения инструментов; вызовы Ollama преобразуются в формат tool_calls;
- response_format — форматы json_object и json_schema;
- keep_alive — переопределение времени удержания модели в памяти.

Можно использовать только активную модель. Запрос к другой модели возвращает HTTP 409. При недоступной Ollama Gateway возвращает HTTP 503. Потоковый ответ завершается строкой data: [DONE].

### POST /v1/completions

Упрощённый адаптер Completion API: строка prompt передаётся в Ollama как пользовательское сообщение. Для новых интеграций используйте Chat Completions.

## Административный API

Все административные маршруты используют cookie браузерной сессии, кроме /health.

| Метод | Путь | Назначение |
|---|---|---|
| GET | /health | Проверка работоспособности контейнера |
| POST | /api/auth/login | Вход администратора |
| POST | /api/auth/logout | Завершение сессии |
| POST | /api/auth/password | Изменение пароля администратора |
| GET | /api/auth/me | Текущая учётная запись |
| GET | /api/system/status | Доступность Ollama и активная модель |
| GET | /api/models | Каталог моделей и список загруженных моделей |
| POST | /api/models/activate | Загрузить и выбрать модель |
| POST | /api/models/deactivate | Выгрузить модели |
| DELETE | /api/models/{model} | Удалить модель |
| GET/PUT | /api/models/{model}/config | Прочитать или сохранить параметры модели |
| POST | /api/models/import/huggingface/files | Получить GGUF-файлы репозитория Hugging Face |
| POST | /api/models/import/pull | Скачать модель по имени из библиотеки Ollama |
| POST | /api/models/import/url | Скачать GGUF по HTTP/HTTPS URL |
| POST | /api/models/import/upload | Загрузить GGUF через браузер |
| GET | /api/models/import/jobs/{id} | Статус и прогресс задания импорта |
| DELETE | /api/models/import/jobs/{id} | Отмена выполняющегося задания |
| GET/POST | /api/tokens | Список и создание API-токенов |
| PUT | /api/tokens/{id}/status | Временно включить или отключить токен |
| DELETE | /api/tokens/{id} | Отозвать токен |
| GET/PUT | /api/settings | Параметры генерации и Ollama keep-alive |
| GET | /api/logs | Журнал операций |
| GET | /api/conversations | Список диалогов |
| GET | /api/conversations/{id}/messages | История диалога |
| DELETE | /api/conversations/{id} | Удалить диалог |
| POST | /api/playground/chat | Потоковая генерация из Playground |

Маршруты импорта возвращают HTTP 202 и идентификатор фонового задания. Получайте его состояние через GET /api/models/import/jobs/{id}.

## Коды ошибок

- 400 — некорректный запрос или неподдерживаемая настройка;
- 401 — недействительная браузерная сессия или API-токен;
- 403 — заголовок Origin не совпадает с текущим Host и схемой запроса;
- 404 — ресурс не найден;
- 409 — конфликт состояния, например попытка удалить активную модель;
- 413 — размер загрузки превышает лимит;
- 415 — неподдерживаемый тип файла; для импорта поддерживается GGUF;
- 422 — ошибка проверки входных данных;
- 429 — превышен лимит неудачных попыток входа;
- 502 — Ollama вернула ошибку операции;
- 503 — Ollama недоступна.

Полный токен возвращается только при создании. В базе хранятся хеши токенов.
