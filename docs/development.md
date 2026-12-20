# Development

## Requirements

- Python 3.12
- Node.js 22 and npm
- Docker Engine + Compose plugin for deployment
- Ollama running locally for hardware integration tests

## Backend

    cd apps/backend
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements-dev.txt
    export ADMIN_PASSWORD='a-long-local-test-password'
    export AGENT_TOKEN='a-local-agent-secret-with-at-least-32-chars'
    export DATABASE_PATH='./llm-control-dev.db'
    export UPLOADS_PATH='./uploads'
    export COOKIE_SECURE=false
    export PUBLIC_BASE_URL=http://localhost:5173
    uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

Run tests:

    cd apps/backend
    pytest -q

## Frontend

    cd apps/frontend
    npm install
    npm run dev

Vite proxies API and Agent paths to localhost:8000. Login uses the Backend bootstrap administrator. The Backend's PUBLIC_BASE_URL must match the browser origin in development, normally http://localhost:5173.

    npm test
    npm run build

## Windows Agent

See docs/windows-agent.md. At minimum configure LLM_CONTROL_URL, LLM_AGENT_TOKEN, OLLAMA_URL and LLM_AGENT_ALLOWED_ROOTS before running main.py.

## Integration workflow

1. Start Ollama on the Windows PC with its API bound to localhost.
2. Start the Backend with a long random AGENT_TOKEN.
3. Start the Agent with the same token.
4. Sign in to the UI, synchronize models and activate one.
5. Create a client API token.
6. Verify GET /v1/models, then a streaming POST /v1/chat/completions.
7. Test disconnecting the Agent while leaving the UI and Backend online.

## Code quality

The GitHub Actions workflow compiles and tests the Backend and Agent, runs frontend unit tests, and performs a production frontend build. Hardware-dependent scenarios need a real Windows Ollama host and are not simulated by CI.
