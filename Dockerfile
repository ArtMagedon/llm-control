# Собираем интерфейс.
FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY apps/frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY apps/frontend/ ./
RUN npm run build

# В итоговом образе находится FastAPI и собранный React-интерфейс.
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STATIC_DIR=/app/static \
    DATABASE_PATH=/data/llm-control.db \
    UPLOADS_PATH=/data/uploads

WORKDIR /app
COPY apps/backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/backend/app ./app
COPY --from=frontend-build /frontend/dist ./static

RUN useradd --create-home --uid 10001 llmcontrol \
    && mkdir -p /data/uploads \
    && chown -R llmcontrol:llmcontrol /app /data
USER llmcontrol

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
