#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/deploy"
if [[ ! -f .env ]]; then
  echo "Missing deploy/.env. Copy deploy/.env.example to deploy/.env and configure secrets." >&2
  exit 1
fi
docker compose config >/dev/null
docker compose up -d --build
docker compose ps
