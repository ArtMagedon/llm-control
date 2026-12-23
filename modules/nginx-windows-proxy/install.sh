#!/usr/bin/env bash
set -Eeuo pipefail

MODULE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="${MODULE_DIR}/nginx/llm-control.conf.template"

WINDOWS_HOST="192.168.1.11"
WINDOWS_PORT="8081"
SERVER_NAME="llm.mikosmart.opik.net"
CERT_DIR=""
SKIP_UPSTREAM_CHECK=0

usage() {
    cat <<'USAGE'
Install an Nginx reverse proxy for LLM Control running on Windows.

Usage:
  sudo ./install.sh [options]

Options:
  --windows-host HOST      Windows PC IP address or hostname (default: 192.168.1.11)
  --windows-port PORT      LLM Control port (default: 8081)
  --server-name DOMAIN     Public site hostname (default: llm.mikosmart.opik.net)
  --cert-dir PATH          Let's Encrypt directory (default: /etc/letsencrypt/live/DOMAIN)
  --skip-upstream-check    Skip the Windows /health check before installation
  -h, --help               Show this help message

The script backs up the current configuration and runs nginx -t before reloading Nginx.
USAGE
}

while (($#)); do
    case "$1" in
        --windows-host)
            [[ $# -ge 2 ]] || { echo "--windows-host requires a value." >&2; exit 2; }
            WINDOWS_HOST="$2"; shift 2 ;;
        --windows-port)
            [[ $# -ge 2 ]] || { echo "--windows-port requires a value." >&2; exit 2; }
            WINDOWS_PORT="$2"; shift 2 ;;
        --server-name)
            [[ $# -ge 2 ]] || { echo "--server-name requires a value." >&2; exit 2; }
            SERVER_NAME="$2"; shift 2 ;;
        --cert-dir)
            [[ $# -ge 2 ]] || { echo "--cert-dir requires a value." >&2; exit 2; }
            CERT_DIR="$2"; shift 2 ;;
        --skip-upstream-check)
            SKIP_UPSTREAM_CHECK=1; shift ;;
        -h|--help)
            usage; exit 0 ;;
        *)
            echo "Unknown option: $1" >&2
            usage
            exit 2 ;;
    esac
done

if [[ ! "$WINDOWS_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]]; then
    echo "Invalid --windows-host: use an IPv4 address or DNS hostname." >&2
    exit 2
fi
if [[ ! "$WINDOWS_PORT" =~ ^[0-9]{1,5}$ ]] || ((10#$WINDOWS_PORT < 1 || 10#$WINDOWS_PORT > 65535)); then
    echo "Invalid --windows-port." >&2
    exit 2
fi
if [[ ! "$SERVER_NAME" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]]; then
    echo "Invalid --server-name." >&2
    exit 2
fi

if [[ -z "$CERT_DIR" ]]; then
    CERT_DIR="/etc/letsencrypt/live/${SERVER_NAME}"
fi
if [[ ! "$CERT_DIR" =~ ^/[A-Za-z0-9_./-]+$ || "$CERT_DIR" == *".."* ]]; then
    echo "Invalid --cert-dir: an absolute path without '..' is required." >&2
    exit 2
fi

if ((EUID != 0)); then
    command -v sudo >/dev/null 2>&1 || { echo "Run this script as root (sudo was not found)." >&2; exit 1; }
    SUDO_ARGS=(
        --windows-host "$WINDOWS_HOST"
        --windows-port "$WINDOWS_PORT"
        --server-name "$SERVER_NAME"
        --cert-dir "$CERT_DIR"
    )
    if ((SKIP_UPSTREAM_CHECK == 1)); then
        SUDO_ARGS+=(--skip-upstream-check)
    fi
    exec sudo -E bash "$0" "${SUDO_ARGS[@]}"
fi

command -v nginx >/dev/null 2>&1 || { echo "Nginx is not installed." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 is required for safe parameter substitution." >&2; exit 1; }
command -v systemctl >/dev/null 2>&1 || { echo "systemctl was not found; Ubuntu/Debian with systemd is expected." >&2; exit 1; }
[[ -f "$TEMPLATE" ]] || { echo "Template not found: $TEMPLATE" >&2; exit 1; }
[[ -f "${CERT_DIR}/fullchain.pem" ]] || { echo "TLS certificate not found: ${CERT_DIR}/fullchain.pem" >&2; exit 1; }
[[ -f "${CERT_DIR}/privkey.pem" ]] || { echo "TLS private key not found: ${CERT_DIR}/privkey.pem" >&2; exit 1; }
[[ -d /etc/nginx/sites-available && -d /etc/nginx/sites-enabled ]] || {
    echo "/etc/nginx/sites-available and sites-enabled were not found. This module expects the standard Nginx directory layout on Ubuntu." >&2
    exit 1
}

AVAILABLE="/etc/nginx/sites-available/llm-control"
ENABLED="/etc/nginx/sites-enabled/llm-control"
UPSTREAM_URL="http://${WINDOWS_HOST}:${WINDOWS_PORT}"
BACKUP_ROOT="/etc/nginx/backups"
mkdir -p "$BACKUP_ROOT"
BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/llm-control-windows-proxy-$(date +%Y%m%d-%H%M%S)-XXXXXX")"

if ((SKIP_UPSTREAM_CHECK == 0)); then
    command -v curl >/dev/null 2>&1 || { echo "curl is required to check the Windows /health endpoint. Install curl or use --skip-upstream-check." >&2; exit 1; }
    echo "Checking Windows LLM Control: ${UPSTREAM_URL}/health"
    if ! curl --fail --silent --show-error --connect-timeout 3 --max-time 8 "${UPSTREAM_URL}/health" >/dev/null; then
        echo "The Windows PC is unreachable. The Nginx configuration has not been changed." >&2
        echo "Check the network route/VPN, Docker Compose, Windows Firewall, and port ${WINDOWS_PORT}." >&2
        echo "If the health check cannot be performed now, retry with --skip-upstream-check." >&2
        exit 1
    fi
fi

nginx -t

if [[ -e "$AVAILABLE" || -L "$AVAILABLE" ]]; then
    cp -a "$AVAILABLE" "$BACKUP_DIR/sites-available-llm-control"
else
    touch "$BACKUP_DIR/sites-available-was-absent"
fi

if [[ -e "$ENABLED" || -L "$ENABLED" ]]; then
    cp -a "$ENABLED" "$BACKUP_DIR/sites-enabled-llm-control"
else
    touch "$BACKUP_DIR/sites-enabled-was-absent"
fi

RENDERED="$(mktemp)"
CHANGED=0

rollback_on_error() {
    status=$?
    if ((status != 0 && CHANGED == 1)); then
        echo "Installation failed. Restoring the previous configuration..." >&2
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
        nginx -t && systemctl reload nginx || true
        echo "Backup directory: $BACKUP_DIR" >&2
    fi
    rm -f "${RENDERED:-}"
    exit "$status"
}
trap rollback_on_error EXIT

python3 - "$TEMPLATE" "$RENDERED" "${WINDOWS_HOST}:${WINDOWS_PORT}" "$SERVER_NAME" "$CERT_DIR" <<'PY'
from pathlib import Path
import sys

source, destination, upstream, server_name, cert_dir = sys.argv[1:]
template = Path(source).read_text(encoding="utf-8")
replacements = {
    "__WINDOWS_UPSTREAM__": upstream,
    "__SERVER_NAME__": server_name,
    "__CERT_DIR__": cert_dir,
}
for marker, value in replacements.items():
    if marker not in template:
        raise SystemExit(f"Template marker is missing: {marker}")
    template = template.replace(marker, value)
Path(destination).write_text(template, encoding="utf-8")
PY

CHANGED=1
install -m 0644 "$RENDERED" "$AVAILABLE"
ln -sfn "$AVAILABLE" "$ENABLED"

nginx -t
systemctl reload nginx

CHANGED=0
trap - EXIT
rm -f "$RENDERED"

echo
echo "Nginx has been successfully switched to Windows LLM Control."
echo "Public URL: https://${SERVER_NAME}"
echo "Upstream: ${UPSTREAM_URL}"
echo "Routes /, /api/*, and /v1/* are forwarded to Windows."
echo "Previous site backup: ${BACKUP_DIR}"
