#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
    echo "Usage: sudo $0 /etc/nginx/backups/llm-control-windows-proxy-..." >&2
}

if (($# != 1)); then
    usage
    exit 2
fi

BACKUP_DIR="$1"
if ((EUID != 0)); then
    command -v sudo >/dev/null 2>&1 || { echo "Root privileges are required for rollback." >&2; exit 1; }
    exec sudo -E bash "$0" "$BACKUP_DIR"
fi

AVAILABLE="/etc/nginx/sites-available/llm-control"
ENABLED="/etc/nginx/sites-enabled/llm-control"

[[ -d "$BACKUP_DIR" ]] || { echo "Backup directory not found: $BACKUP_DIR" >&2; exit 1; }
command -v nginx >/dev/null 2>&1 || { echo "Nginx is not installed." >&2; exit 1; }
command -v systemctl >/dev/null 2>&1 || { echo "systemctl was not found." >&2; exit 1; }

CURRENT="$(mktemp -d /tmp/llm-control-nginx-rollback-XXXXXX)"
if [[ -e "$AVAILABLE" || -L "$AVAILABLE" ]]; then
    cp -a "$AVAILABLE" "$CURRENT/sites-available-llm-control"
fi
if [[ -e "$ENABLED" || -L "$ENABLED" ]]; then
    cp -a "$ENABLED" "$CURRENT/sites-enabled-llm-control"
fi

restore_current() {
    rm -f "$AVAILABLE" "$ENABLED"
    if [[ -e "$CURRENT/sites-available-llm-control" || -L "$CURRENT/sites-available-llm-control" ]]; then
        cp -a "$CURRENT/sites-available-llm-control" "$AVAILABLE"
    fi
    if [[ -e "$CURRENT/sites-enabled-llm-control" || -L "$CURRENT/sites-enabled-llm-control" ]]; then
        cp -a "$CURRENT/sites-enabled-llm-control" "$ENABLED"
    fi
}

if [[ -e "$BACKUP_DIR/sites-available-llm-control" || -L "$BACKUP_DIR/sites-available-llm-control" ]]; then
    rm -f "$AVAILABLE"
    cp -a "$BACKUP_DIR/sites-available-llm-control" "$AVAILABLE"
else
    rm -f "$AVAILABLE"
fi

if [[ -e "$BACKUP_DIR/sites-enabled-llm-control" || -L "$BACKUP_DIR/sites-enabled-llm-control" ]]; then
    rm -f "$ENABLED"
    cp -a "$BACKUP_DIR/sites-enabled-llm-control" "$ENABLED"
else
    rm -f "$ENABLED"
fi

if ! nginx -t; then
    echo "The restored configuration failed nginx -t. Reverting to the previous state." >&2
    restore_current
    nginx -t || true
    exit 1
fi

systemctl reload nginx
echo "The previous Nginx configuration has been restored from: $BACKUP_DIR"
echo "The state before rollback was saved to: $CURRENT"
