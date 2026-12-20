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
Установка Nginx reverse proxy к LLM Control на Windows.

Использование:
  sudo ./install.sh [параметры]

Параметры:
  --windows-host HOST       IP/имя Windows-ПК (по умолчанию 192.168.1.11)
  --windows-port PORT       Порт LLM Control (по умолчанию 8081)
  --server-name DOMAIN     Публичное имя сайта (по умолчанию llm.mikosmart.opik.net)
  --cert-dir PATH          Каталог Let's Encrypt (по умолчанию /etc/letsencrypt/live/DOMAIN)
  --skip-upstream-check    Не проверять Windows /health перед установкой
  -h, --help               Показать справку

Скрипт сохраняет текущую конфигурацию и выполняет nginx -t перед reload.
USAGE
}

while (($#)); do
    case "$1" in
        --windows-host)
            [[ $# -ge 2 ]] || { echo "Для --windows-host требуется значение" >&2; exit 2; }
            WINDOWS_HOST="$2"; shift 2 ;;
        --windows-port)
            [[ $# -ge 2 ]] || { echo "Для --windows-port требуется значение" >&2; exit 2; }
            WINDOWS_PORT="$2"; shift 2 ;;
        --server-name)
            [[ $# -ge 2 ]] || { echo "Для --server-name требуется значение" >&2; exit 2; }
            SERVER_NAME="$2"; shift 2 ;;
        --cert-dir)
            [[ $# -ge 2 ]] || { echo "Для --cert-dir требуется значение" >&2; exit 2; }
            CERT_DIR="$2"; shift 2 ;;
        --skip-upstream-check)
            SKIP_UPSTREAM_CHECK=1; shift ;;
        -h|--help)
            usage; exit 0 ;;
        *)
            echo "Неизвестный параметр: $1" >&2
            usage
            exit 2 ;;
    esac
done

if [[ ! "$WINDOWS_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]]; then
    echo "Некорректный --windows-host: используйте IPv4 или DNS-имя." >&2
    exit 2
fi
if [[ ! "$WINDOWS_PORT" =~ ^[0-9]{1,5}$ ]] || ((10#$WINDOWS_PORT < 1 || 10#$WINDOWS_PORT > 65535)); then
    echo "Некорректный --windows-port." >&2
    exit 2
fi
if [[ ! "$SERVER_NAME" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]]; then
    echo "Некорректный --server-name." >&2
    exit 2
fi

if [[ -z "$CERT_DIR" ]]; then
    CERT_DIR="/etc/letsencrypt/live/${SERVER_NAME}"
fi
if [[ ! "$CERT_DIR" =~ ^/[A-Za-z0-9_./-]+$ || "$CERT_DIR" == *".."* ]]; then
    echo "Некорректный --cert-dir: требуется абсолютный путь без '..'." >&2
    exit 2
fi

if ((EUID != 0)); then
    command -v sudo >/dev/null 2>&1 || { echo "Запустите скрипт от root (sudo не найден)." >&2; exit 1; }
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

command -v nginx >/dev/null 2>&1 || { echo "Nginx не установлен." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "Для безопасной подстановки параметров нужен python3." >&2; exit 1; }
command -v systemctl >/dev/null 2>&1 || { echo "Не найден systemctl; ожидается Ubuntu/Debian с systemd." >&2; exit 1; }
[[ -f "$TEMPLATE" ]] || { echo "Не найден шаблон: $TEMPLATE" >&2; exit 1; }
[[ -f "${CERT_DIR}/fullchain.pem" ]] || { echo "Не найден TLS-сертификат: ${CERT_DIR}/fullchain.pem" >&2; exit 1; }
[[ -f "${CERT_DIR}/privkey.pem" ]] || { echo "Не найден TLS-ключ: ${CERT_DIR}/privkey.pem" >&2; exit 1; }
[[ -d /etc/nginx/sites-available && -d /etc/nginx/sites-enabled ]] || {
    echo "Не найдены /etc/nginx/sites-available и sites-enabled. Модуль рассчитан на стандартную структуру Nginx в Ubuntu." >&2
    exit 1
}

AVAILABLE="/etc/nginx/sites-available/llm-control"
ENABLED="/etc/nginx/sites-enabled/llm-control"
UPSTREAM_URL="http://${WINDOWS_HOST}:${WINDOWS_PORT}"
BACKUP_ROOT="/etc/nginx/backups"
mkdir -p "$BACKUP_ROOT"
BACKUP_DIR="$(mktemp -d "${BACKUP_ROOT}/llm-control-windows-proxy-$(date +%Y%m%d-%H%M%S)-XXXXXX")"

if ((SKIP_UPSTREAM_CHECK == 0)); then
    command -v curl >/dev/null 2>&1 || { echo "Для проверки Windows /health нужен curl. Установите curl или используйте --skip-upstream-check." >&2; exit 1; }
    echo "Проверка Windows LLM Control: ${UPSTREAM_URL}/health"
    if ! curl --fail --silent --show-error --connect-timeout 3 --max-time 8 "${UPSTREAM_URL}/health" >/dev/null; then
        echo "Windows-ПК недоступен. Конфигурация Nginx не изменена." >&2
        echo "Проверьте маршрут/VPN, Docker Compose, Windows Firewall и порт ${WINDOWS_PORT}." >&2
        echo "Если проверка сейчас невозможна, повторите с --skip-upstream-check." >&2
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
        echo "Ошибка установки. Восстанавливаю предыдущую конфигурацию..." >&2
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
        echo "Резервная копия: $BACKUP_DIR" >&2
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
echo "Nginx успешно переключён на Windows LLM Control."
echo "Публичный адрес: https://${SERVER_NAME}"
echo "Upstream: ${UPSTREAM_URL}"
echo "Маршруты /, /api/* и /v1/* передаются на Windows."
echo "Резервная копия предыдущего сайта: ${BACKUP_DIR}"
