
# Локальная разработка

В production FastAPI и собранный React-интерфейс работают в одном Docker-контейнере. Для разработки Backend и Frontend можно запускать отдельно, а Ollama оставить нативной в Windows.

## Требования

- Python 3.12;
- Node.js 22 и npm;
- Docker Desktop — для проверки production-образа;
- Ollama на Windows — для реальных интеграционных запросов.

## Backend

PowerShell из корня репозитория:

~~~powershell
cd apps/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

$env:ADMIN_USERNAME = "admin"
$env:ADMIN_PASSWORD = "local-development-password-long"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
$env:DATABASE_PATH = "./data/llm-control-dev.db"
$env:UPLOADS_PATH = "./data/uploads"
$env:COOKIE_SECURE = "false"
$env:OLLAMA_TIMEOUT_SECONDS = "30"
$env:GENERATION_TIMEOUT_SECONDS = "1800"

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

Для локальной разработки Backend обращается к Ollama через loopback Windows. В Docker используется другое значение OLLAMA_BASE_URL: http://host.docker.internal:11434.

Тесты Backend:

~~~powershell
cd apps/backend
pytest -q
~~~

## Frontend

Во втором PowerShell-окне:

~~~powershell
cd apps/frontend
npm install
npm run dev
~~~

Vite запускает dev-сервер на порту 5173 и проксирует /api и /v1 на Backend 127.0.0.1:8000.

Проверки и production-сборка:

~~~powershell
npm test
npm run build
npm run test:e2e
~~~

## Проверка Docker-образа

Из корня репозитория:

~~~powershell
docker build -t llm-control:dev .
docker compose up -d
docker compose logs -f
~~~

В Compose используется именованный том для БД и временных файлов. При разработке не запускайте параллельно два Backend на одном файле SQLite.

## Примечания

- В unit-тестах сетевые обращения к Ollama подменяются моками; наличие GPU не требуется для CI.
- Для реальной интеграционной проверки Ollama должна быть запущена и содержать хотя бы одну модель.
- Не коммитьте .env, локальную БД, временные GGUF-файлы или веса моделей.
