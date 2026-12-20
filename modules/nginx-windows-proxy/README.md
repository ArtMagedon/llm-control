# Модуль Nginx → Windows LLM Control

Модуль настраивает Nginx на сервере как TLS reverse proxy к LLM Control, работающему на Windows-ПК. Само приложение, Gateway и Ollama остаются на Windows. Nginx завершает HTTPS и передаёт запросы по внутренней сети на Windows TCP/8081.

## Схема

~~~text
OpenCode / browser
       |
       | HTTPS :443
       v
Linux server (MikoServer)
Nginx : llm.mikosmart.opik.net
       |
       | HTTP :8081 over LAN/VPN
       v
Windows PC :192.168.1.11
Docker Desktop : LLM Control
       |
       | HTTP host.docker.internal:11434
       v
Native Ollama → CPU / NVIDIA GPU
~~~

Nginx передаёт на Windows **весь сайт**: корневую страницу, административный API, OpenAI API, загрузку GGUF и потоковые ответы. Это позволяет открывать интерфейс через домен, а OpenCode подключать по тому же домену. Старые upstream на localhost:8000 и localhost:8085 больше не используются этим virtual host.

## Сетевые требования

Nginx-сервер должен иметь прямой сетевой маршрут до Windows-ПК на TCP/8081. По текущей адресации MikoServer использует 192.168.1.13, а Windows-ПК — 192.168.1.11.

Если сервер и Windows находятся в разных сетях или за разными NAT, сначала организуйте приватный маршрут через WireGuard/Tailscale либо другую VPN и укажите VPN-IP Windows-ПК в параметре windows-host. Модуль **не создаёт VPN**. Не публикуйте Windows TCP/8081 и Ollama TCP/11434 в Интернет.

## 1. Настройка Windows-ПК

Сначала один раз запустите LLM Control, чтобы был создан файл .env:

~~~powershell
.\scripts\start.ps1
~~~

Откройте PowerShell **от имени администратора** в корне репозитория и создайте точечное правило Firewall:

~~~powershell
.\modules\nginx-windows-proxy\configure-windows.ps1 -NginxServerIP 192.168.1.13
~~~

Скрипт:
- добавляет разрешающее правило для входящего TCP/8081 от IP Nginx-сервера в профиле Private. Проверьте, чтобы в Windows Firewall не осталось других более широких правил, разрешающих этот порт;
- записывает этот IP в FORWARDED_ALLOW_IPS файла .env;
- устанавливает COOKIE_SECURE=true, чтобы браузерная сессия передавалась только по HTTPS;
- пересоздаёт контейнер, чтобы Uvicorn доверял X-Forwarded-Proto от разрешённого reverse proxy.

При необходимости адрес Nginx, видимый самому Windows Firewall, и адрес TCP-клиента, который видит Uvicorn внутри контейнера, могут различаться из-за Docker Desktop/сетевого NAT. В таком случае посмотрите адрес клиента в access log:

~~~powershell
docker compose logs --since 5m llm-control
~~~

И передайте фактический IP для Uvicorn отдельно:

~~~powershell
.\modules\nginx-windows-proxy\configure-windows.ps1 -NginxServerIP 192.168.1.13 -UvicornProxyPeerIP 192.168.65.1
~~~

192.168.65.1 здесь только пример: используйте IP, который действительно виден в журнале. NginxServerIP остаётся реальным IP сервера для правила Windows Firewall.

После настройки открывайте панель через HTTPS-домен Nginx. Прямой вход через HTTP на LAN-адрес Windows не сможет использовать Secure-cookie. Для возврата к локальному HTTP-режиму измените COOKIE_SECURE=false в .env и пересоздайте контейнер.

## 2. Установка на Nginx-сервере

На сервере Ubuntu/Debian должны быть установлены Nginx, curl, Python 3 и systemd. Должен существовать действующий Let's Encrypt сертификат для llm.mikosmart.opik.net:

- /etc/letsencrypt/live/llm.mikosmart.opik.net/fullchain.pem
- /etc/letsencrypt/live/llm.mikosmart.opik.net/privkey.pem

Получите репозиторий на сервере или скопируйте туда каталог modules/nginx-windows-proxy. Например:

~~~bash
git clone --depth 1 https://github.com/ArtMagedon/llm-control.git /opt/llm-control
cd /opt/llm-control
~~~

Запустите установщик:

~~~bash
sudo ./modules/nginx-windows-proxy/install.sh \
  --windows-host 192.168.1.11 \
  --windows-port 8081 \
  --server-name llm.mikosmart.opik.net
~~~

По умолчанию установщик:
1. проверяет доступность HTTP health endpoint Windows LLM Control;
2. проверяет наличие TLS-сертификата и текущую конфигурацию Nginx;
3. сохраняет прежний конфиг и ссылку sites-enabled в /etc/nginx/backups/;
4. устанавливает новый virtual host;
5. выполняет nginx -t и только при успешной проверке делает systemctl reload nginx.

Если Windows временно недоступен, но требуется установить конфигурацию заранее, можно добавить параметр skip-upstream-check. В этом случае Nginx будет возвращать 502/504 до восстановления связи с Windows.

Параметры windows-host, windows-port, server-name и cert-dir позволяют адаптировать установку к другой адресации и домену.

## 3. Проверка

На Nginx-сервере:

~~~bash
curl -fsS http://192.168.1.11:8081/health
sudo nginx -t
curl -I https://llm.mikosmart.opik.net/
~~~

Проверка API-моделей требует токена, созданного в интерфейсе LLM Control:

~~~bash
curl -fsS \
  -H "Authorization: Bearer <API_TOKEN>" \
  https://llm.mikosmart.opik.net/v1/models
~~~

OpenCode подключается к:

~~~text
https://llm.mikosmart.opik.net/v1
~~~

## 4. Откат

Установщик печатает путь к резервной копии. Передайте этот путь скрипту отката:

~~~bash
sudo ./modules/nginx-windows-proxy/rollback.sh \
  /etc/nginx/backups/llm-control-windows-proxy-YYYYMMDD-HHMMSS-XXXXXX
~~~

Откат также выполняет nginx -t до reload и сохраняет текущее состояние перед восстановлением.

## Безопасность

- Публичные подключения заканчиваются на HTTPS Nginx.
- Соединение Nginx → Windows использует HTTP; используйте только доверенную LAN или VPN.
- скрипт создаёт правило Windows Firewall с источником Nginx-сервер; существующие более широкие правила для TCP/8081 нужно проверить и при необходимости удалить или сузить.
- Uvicorn доверяет proxy headers только от IP, заданного в FORWARDED_ALLOW_IPS. Не устанавливайте звездочку: Uvicorn предупреждает, что доверие всем источникам позволяет подделывать адрес клиента и схему запроса.
- Ollama API TCP/11434 не должен быть доступен с Nginx-сервера или из Интернета: к нему подключается только контейнер LLM Control через host.docker.internal.
- Не создавайте проброс портов 8081 и 11434 на маршрутизаторе.
