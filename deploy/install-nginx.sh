#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SOURCE="$ROOT/deploy/nginx/llm-control.conf"
TARGET="/etc/nginx/sites-available/llm-control"
if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo." >&2
  exit 1
fi
install -m 0644 "$SOURCE" "$TARGET"
ln -sfn "$TARGET" /etc/nginx/sites-enabled/llm-control
nginx -t
echo "Nginx config installed. Ensure the TLS certificate exists, then reload Nginx."
