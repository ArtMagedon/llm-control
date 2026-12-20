# Разработка

Эта инструкция описывает запуск компонентов в локальной среде разработки. Инструкции по развёртыванию серверной версии на MikoServer находятся в [deploy/README.md](../deploy/README.md).

## Требования

- Python 3.12.
- Node.js 22 и npm.
- Docker Engine и плагин Docker Compose — для серверного развёртывания.
- Запущенная локально Ollama — для интеграционных проверок с реальным оборудованием.

## Backend

Из корня репозитория перейдите в каталог Backend:

    cd apps/backend
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-dev.txt

Задайте переменные окружения для локальной разработки:

    export ADMIN_PASSWORD='a-long-local-test-password'
    export AGENT_TOKEN='a-local-agent-secret-with-at-least-32-chars'
    export DATABASE_PATH='./llm-control-dev.db'
    export UPLOADS_PATH='./uploads'
    export COOKIE_SECURE=false
    export PUBLIC_BASE_URL=http://localhost:5173

Запустите сервер разработки:

    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

Запуск тестов Backend из корня репозитория:

    cd apps/backend
    pytest -q

Команды активации виртуального окружения выше приведены для Linux/macOS. В Windows PowerShell используйте соответствующий скрипт активации из каталога `.venv\Scripts`.

## Frontend

    cd apps/frontend
    npm install
    npm run dev

Vite проксирует запросы API и Agent к `localhost:8000`. Для входа используется администратор, создаваемый при первой инициализации Backend. Значение `PUBLIC_BASE_URL` Backend должно совпадать с origin браузера в среде разработки; обычно это `http://localhost:5173`.

Запуск проверок и production-сборки:

    npm test
    npm run build

## Windows Agent

Инструкции по установке приведены в [docs/windows-agent.md](windows-agent.md). Перед запуском `main.py` как минимум настройте `LLM_CONTROL_URL`, `LLM_AGENT_TOKEN`, `OLLAMA_URL` и `LLM_AGENT_ALLOWED_ROOTS`.

## Последовательность интеграционной проверки

1. Запустите Ollama на Windows-ПК, оставив её API доступным только на localhost.
2. Запустите Backend с длинным случайным значением `AGENT_TOKEN`.
3. Запустите Agent с тем же значением токена.
4. Войдите в веб-интерфейс, синхронизируйте список моделей и активируйте одну из них.
5. Создайте пользовательский API-токен.
6. Проверьте `GET /v1/models`, затем отправьте потоковый запрос `POST /v1/chat/completions`.
7. Отключите Agent, оставив веб-интерфейс и Backend работающими.

## Качество кода

GitHub Actions компилирует и тестирует Backend и Agent, запускает модульные тесты Frontend, выполняет Playwright E2E-проверки и собирает production-версию Frontend. Сценарии, зависящие от реального оборудования, требуют Windows-хоста с Ollama и не имитируются в CI.
