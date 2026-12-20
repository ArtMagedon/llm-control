# Развёртывание LLM Control

Полная инструкция по развёртыванию всех компонентов проекта:

- **MikoServer (Ubuntu Server):** Nginx, Frontend, Backend, OpenAI-совместимый API Gateway и SQLite.
- **Windows-ПК:** Ollama, модели и Windows Agent.
- **Клиенты:** браузер, OpenCode и другие приложения, совместимые с OpenAI Chat Completions API.

Инструкция сверена с текущими файлами репозитория: Docker Compose, Dockerfile обоих приложений, скрипт запуска, установщик Nginx и установщик Windows Agent.

## 1. Архитектура и сетевые границы

~~~text
Интернет / браузер / OpenCode
          |
          | HTTPS :443
          v
  llm.mikosmart.opik.net
          |
          v
   Nginx на MikoServer
      |       |       |
      |       |       +---- /agent/ws (WebSocket)
      |       |
      |       +------------ /api и /v1
      |
      +-------------------- / (Frontend)
          |       |
          v       v
    Frontend    Backend + API Gateway
    127.0.0.1   127.0.0.1:8000
    :8085           |
                    +---- SQLite в Docker volume
                    |
                    +<--- исходящее WSS-соединение
                              |
                              v
                         Windows Agent
                              |
                              v
                   Ollama 127.0.0.1:11434
                              |
                              v
                         LLM-модели
~~~

Backend работает в сетевом режиме хоста, чтобы отправлять широковещательные пакеты Wake-on-LAN. При этом Uvicorn привязывается только к 127.0.0.1:8000. Frontend публикует порт только на 127.0.0.1:8085. Публичной точкой входа является Nginx.

Windows Agent сам устанавливает исходящее WSS-соединение к серверу. На Windows-ПК не нужно открывать входящие порты. Ollama должна быть доступна только локально по адресу 127.0.0.1:11434.

### Порты

| Узел | Порт | Протокол | Назначение | Публичный доступ |
|---|---:|---|---|---|
| MikoServer | 80 | TCP | HTTP → HTTPS, ACME | Да |
| MikoServer | 443 | TCP | Веб-интерфейс, API, Agent WSS | Да |
| MikoServer | 8000 | TCP | Backend | Нет, loopback |
| MikoServer | 8085 | TCP | Frontend | Нет, loopback |
| Windows-ПК | 11434 | TCP | Ollama API | Нет, localhost |

Не открывайте в Интернет порты 8000, 8085 и 11434.

## 2. Предварительные требования

### MikoServer

- Ubuntu Server 24.04 LTS или совместимая версия.
- Docker Engine и плагин Docker Compose.
- Git, Nginx и Certbot.
- DNS A-запись llm.mikosmart.opik.net, указывающая на публичный IP MikoServer.
- Перенаправление TCP-портов 80 и 443 на LAN-IP MikoServer.

Проверка:

~~~bash
docker --version
docker compose version
git --version
nginx -v
~~~

Если Git, Nginx или Certbot не установлены:

~~~bash
sudo apt update
sudo apt install -y git nginx certbot
~~~

Docker Engine и Compose устанавливаются по официальной инструкции Docker для Ubuntu. Убедитесь, что команда docker compose version работает.

### Windows-ПК

- Windows 10 или Windows 11.
- Python 3.12 и команда py -3.12.
- Установленная Ollama.
- Git или локальная копия репозитория.
- Сетевой доступ к https://llm.mikosmart.opik.net.

## 3. Подготовка MikoServer

### 3.1. DNS, маршрутизатор и firewall

Создайте DNS-запись:

| Тип | Имя | Значение |
|---|---|---|
| A | llm | Публичный IP MikoServer |

AAAA-запись добавляйте только при реально настроенном и доступном IPv6.

На маршрутизаторе настройте перенаправление:

- внешний TCP 80 → MikoServer:80;
- внешний TCP 443 → MikoServer:443.

Если используется UFW:

~~~bash
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw status
~~~

Не добавляйте публичные правила для портов 8000 и 8085.

Проверьте DNS:

~~~bash
getent ahosts llm.mikosmart.opik.net
~~~

### 3.2. Клонирование репозитория

Рекомендуемый путь установки — /opt/llm-control:

~~~bash
sudo git clone https://github.com/ArtMagedon/llm-control.git /opt/llm-control
sudo chown -R "$USER":"$USER" /opt/llm-control
cd /opt/llm-control
~~~

Если репозиторий уже существует, повторно клонировать его не нужно. Сначала проверьте локальные изменения, затем обновите:

~~~bash
cd /opt/llm-control
git status
git pull --ff-only
~~~

## 4. Настройка серверного окружения

Перейдите в каталог deploy и создайте рабочий файл:

~~~bash
cd /opt/llm-control/deploy
cp .env.example .env
chmod 600 .env
~~~

Сгенерируйте два разных секрета:

~~~bash
openssl rand -hex 24
openssl rand -hex 32
~~~

Первое значение используйте как пароль администратора, второе — как секрет Agent. Не используйте один секрет для обеих целей.

Откройте файл:

~~~bash
nano .env
~~~

Переменные:

| Переменная | Назначение | Значение / рекомендация |
|---|---|---|
| PUBLIC_BASE_URL | Публичный адрес | https://llm.mikosmart.opik.net |
| ADMIN_USERNAME | Имя администратора | admin |
| ADMIN_PASSWORD | Начальный пароль | Уникальный пароль, минимум 14 символов |
| AGENT_TOKEN | Секрет Windows Agent | Уникальный секрет, минимум 32 символа |
| COOKIE_SECURE | Защищённая cookie | true |
| HEARTBEAT_TIMEOUT_SECONDS | Тайм-аут heartbeat | 30 |
| AGENT_COMMAND_TIMEOUT_SECONDS | Тайм-аут команды Agent | 30 |
| COMPUTE_NODE_ID | Идентификатор узла | main-pc |
| GENERATION_TIMEOUT_SECONDS | Тайм-аут длительной операции | 1800 |
| MAX_UPLOAD_BYTES | Максимальный размер браузерной загрузки | 21474836480 (20 GiB) |
| WAKE_MAC | MAC проводного адаптера Windows-ПК | Пустое значение, если WoL не используется |
| WAKE_BROADCAST | Broadcast-адрес LAN | Указать адрес своей подсети |
| WAKE_PORT | UDP-порт WoL | 9 |
| WAKE_RETRIES | Количество magic packet | 3 |
| WAKE_TIMEOUT_SECONDS | Ожидание переподключения Agent | 30 |

Пример:

~~~dotenv
PUBLIC_BASE_URL=https://llm.mikosmart.opik.net
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<сгенерированный-пароль>
AGENT_TOKEN=<отдельный-сгенерированный-секрет>
COOKIE_SECURE=true
COMPUTE_NODE_ID=main-pc
WAKE_MAC=
WAKE_BROADCAST=192.168.1.255
~~~

192.168.1.255 — только пример для соответствующей подсети. Укажите фактический broadcast-адрес LAN. Для Wake-on-LAN потребуется MAC-адрес проводного сетевого адаптера Windows-ПК, поддерживающего пробуждение.

После редактирования:

~~~bash
chmod 600 .env
~~~

Не добавляйте deploy/.env в Git и не публикуйте его содержимое.

## 5. TLS-сертификат и Nginx

### 5.1. Получение сертификата

Конфигурация Nginx ожидает сертификат Certbot по путям:

- /etc/letsencrypt/live/llm.mikosmart.opik.net/fullchain.pem
- /etc/letsencrypt/live/llm.mikosmart.opik.net/privkey.pem

Если сертификата ещё нет, его можно получить в режиме standalone. Для этого Nginx временно останавливается, поскольку Certbot должен занять порт 80. Это кратковременно затронет остальные сайты на MikoServer.

~~~bash
sudo systemctl stop nginx
sudo certbot certonly --standalone -d llm.mikosmart.opik.net
sudo systemctl start nginx
~~~

Проверьте наличие файлов:

~~~bash
sudo ls -l /etc/letsencrypt/live/llm.mikosmart.opik.net/
~~~

Если на сервере уже настроен другой способ получения сертификатов, его можно использовать, но пути в конфигурации Nginx должны соответствовать фактическому расположению сертификата и ключа.

### 5.2. Установка виртуального хоста

Из корня репозитория:

~~~bash
cd /opt/llm-control
sudo ./deploy/install-nginx.sh
sudo nginx -t
sudo systemctl reload nginx
sudo systemctl status nginx --no-pager
~~~

Скрипт копирует deploy/nginx/llm-control.conf в /etc/nginx/sites-available/llm-control, создаёт ссылку в sites-enabled и проверяет конфигурацию.

Убедитесь, что другой виртуальный хост не использует тот же server_name llm.mikosmart.opik.net.

### 5.3. Маршрутизация Nginx

Конфигурация проекта направляет:

- / — к Frontend на 127.0.0.1:8085;
- /api/ — к Backend на 127.0.0.1:8000;
- /v1/ — к OpenAI-совместимому API Gateway;
- /agent/ws — к WebSocket endpoint Agent;
- /internal/transfers/ — к внутреннему маршруту временной передачи файлов Agent.

Для HTTP настроено перенаправление на HTTPS. Для SSE и передачи файлов отключена буферизация, тайм-ауты увеличены. Лимит размера тела запроса Nginx — 20 GiB.

### 5.4. Проверка продления сертификата

~~~bash
systemctl status certbot.timer --no-pager
sudo certbot renew --dry-run
~~~

Если таймер не активирован, настройте его в соответствии со способом установки Certbot. После обновления сертификата Nginx должен перечитать файлы сертификата; проверьте наличие и работу системного hook или настройте reload Nginx после успешного обновления.

## 6. Запуск Frontend и Backend

Убедитесь, что deploy/.env заполнен. Затем:

~~~bash
cd /opt/llm-control/deploy
docker compose config
./deploy.sh
~~~

Скрипт проверяет наличие .env, валидирует Compose-конфигурацию, собирает образы и запускает контейнеры.

Проверка:

~~~bash
docker compose ps
docker logs --tail 100 llm-control-backend
docker logs --tail 100 llm-control-frontend
~~~

Проверка Backend:

~~~bash
curl -fsS http://127.0.0.1:8000/health
~~~

Ожидаемый ответ:

~~~json
{"status":"ok","service":"llm-control"}
~~~

Проверка Frontend:

~~~bash
curl -I http://127.0.0.1:8085/
~~~

Откройте:

~~~text
https://llm.mikosmart.opik.net/
~~~

При первом запуске Backend создаёт администратора из ADMIN_USERNAME и ADMIN_PASSWORD. После входа смените начальный пароль через интерфейс. Если пользователь уже создан, простое изменение ADMIN_PASSWORD в .env не является процедурой смены пароля — используйте функцию смены пароля в приложении.

Данные SQLite и временные файлы находятся в именованном Docker volume llm_control_data. Compose может добавить к имени префикс проекта. Команда docker compose down сохраняет volume. **Не используйте docker compose down -v при обычном обновлении:** ключ -v удаляет тома и может уничтожить базу данных.

## 7. Установка Ollama и Windows Agent

### 7.1. Проверка Ollama

Установите Ollama на Windows-ПК. API должен быть доступен только локально:

~~~text
http://127.0.0.1:11434
~~~

Проверьте в PowerShell:

~~~powershell
Invoke-RestMethod http://127.0.0.1:11434/api/version
ollama list
~~~

Не настраивайте Ollama на прослушивание 0.0.0.0 и не публикуйте порт 11434 в Интернет. Agent обращается к Ollama через localhost.

### 7.2. Получение репозитория

~~~powershell
git clone https://github.com/ArtMagedon/llm-control.git C:\LLM-Control
cd C:\LLM-Control\agent
~~~

Если копия репозитория уже есть, обновите её после проверки локальных изменений.

### 7.3. Настройка Agent

Создайте файл конфигурации:

~~~powershell
Copy-Item .env.example .env
notepad .env
~~~

Заполните значения:

| Переменная | Назначение |
|---|---|
| LLM_CONTROL_URL | https://llm.mikosmart.opik.net |
| LLM_AGENT_TOKEN | Точное значение AGENT_TOKEN из deploy/.env на MikoServer |
| LLM_AGENT_NODE_ID | Значение COMPUTE_NODE_ID сервера, по умолчанию main-pc |
| OLLAMA_URL | http://127.0.0.1:11434 |
| LLM_AGENT_RECONNECT_INTERVAL | Интервал повторного подключения, по умолчанию 5 секунд |
| LLM_AGENT_HEARTBEAT_INTERVAL | Интервал heartbeat, по умолчанию 10 секунд |
| LLM_AGENT_STAGING_DIR | Каталог временного хранения моделей |
| LLM_AGENT_ALLOWED_ROOTS | Разрешённые корневые каталоги локального импорта GGUF |
| LLM_AGENT_MAX_DOWNLOAD_BYTES | Максимальный размер загрузки в байтах |

Пример:

~~~dotenv
LLM_CONTROL_URL=https://llm.mikosmart.opik.net
LLM_AGENT_TOKEN=<то-же-значение-что-AGENT_TOKEN-на-сервере>
LLM_AGENT_NODE_ID=main-pc
OLLAMA_URL=http://127.0.0.1:11434
LLM_AGENT_RECONNECT_INTERVAL=5
LLM_AGENT_HEARTBEAT_INTERVAL=10
LLM_AGENT_STAGING_DIR=C:\LLM-Control\staging
LLM_AGENT_ALLOWED_ROOTS=C:\Users\YOUR_USER\Downloads;D:\AI\Models
LLM_AGENT_MAX_DOWNLOAD_BYTES=21474836480
~~~

Замените YOUR_USER и пути на реально существующие каталоги. Разрешённые корни разделяются точкой с запятой. Не указывайте весь системный диск без необходимости. Agent ограничивает просмотр и импорт файлов перечисленными каталогами.

### 7.4. Установка и запуск

В PowerShell, из каталога agent:

~~~powershell
Set-ExecutionPolicy -Scope Process Bypass
.\install-agent.ps1
~~~

Установщик создаёт виртуальное окружение Python 3.12, устанавливает зависимости и регистрирует задачу Планировщика Windows с именем LLM Control Agent. По умолчанию задача запускается **при входе текущего пользователя в Windows**.

Для ручной проверки:

~~~powershell
.\run-agent.ps1
~~~

Agent подключается к:

~~~text
wss://llm.mikosmart.opik.net/agent/ws
~~~

В Dashboard состояние узла должно измениться на ONLINE. Если Agent подключился, но Ollama не отвечает, интерфейс покажет OLLAMA_UNAVAILABLE.

### 7.5. Ограничение автозапуска и Wake-on-LAN

Текущий установщик создаёт задачу при входе пользователя, а не системную службу при загрузке Windows. Поэтому Wake-on-LAN может включить ПК, но панель продолжит показывать OFFLINE, пока пользователь не войдёт в Windows и Agent не запустится.

Для автономной работы без интерактивного входа отдельно настройте запуск Ollama и Agent при старте системы и проверьте права учётной записи. Текущий install-agent.ps1 этого не делает автоматически.

## 8. Первичная настройка приложения

1. Откройте https://llm.mikosmart.opik.net.
2. Войдите под именем и паролем из deploy/.env.
3. Убедитесь, что Dashboard показывает ONLINE.
4. Откройте раздел моделей и синхронизируйте список Ollama.
5. Активируйте одну модель. Текущая версия поддерживает одну активную модель и последовательную обработку генерации.
6. Проверьте Playground.
7. В разделе API Tokens создайте отдельный токен для OpenCode или другого клиента. Полное значение показывается только один раз; сохраните его в менеджере секретов.
8. Не используйте AGENT_TOKEN как пользовательский API-токен.

Импорт GGUF доступен через Hugging Face, прямую ссылку, разрешённый локальный каталог Windows-ПК или загрузку через браузер.

## 9. Подключение OpenCode

Базовый адрес API Gateway:

~~~text
https://llm.mikosmart.opik.net/v1
~~~

Создайте API-токен в веб-интерфейсе. Полная конфигурация провайдера OpenCode, переменные окружения и примеры запросов приведены в [инструкции OpenCode](../docs/opencode.md).

OpenCode должен использовать OpenAI-совместимый провайдер, указанный Base URL и пользовательский API-токен. Выбирайте модель, которую возвращает GET /v1/models.

Проверка из Linux:

~~~bash
export LLM_CONTROL_API_KEY='<API-токен>'
curl -fsS https://llm.mikosmart.opik.net/v1/models \
  -H "Authorization: Bearer $LLM_CONTROL_API_KEY"
~~~

Если активная модель не выбрана, API вернёт пустой список. Сначала активируйте модель в веб-интерфейсе.

## 10. Проверка всей цепочки

Проведите проверки по порядку:

1. Nginx: sudo nginx -t и sudo systemctl status nginx.
2. Контейнеры: docker compose ps из каталога deploy.
3. Backend: curl -fsS http://127.0.0.1:8000/health.
4. Frontend: curl -I http://127.0.0.1:8085/.
5. Публичный HTTPS: откройте https://llm.mikosmart.opik.net/.
6. Agent: Dashboard должен показывать ONLINE.
7. Ollama: должны отображаться версия и список моделей.
8. Активируйте модель в интерфейсе.
9. API: выполните авторизованный GET /v1/models.
10. Генерация: отправьте потоковый POST /v1/chat/completions.
11. OpenCode: проверьте генерацию и, если используется, вызов инструментов.
12. Остановите Agent и убедитесь, что веб-интерфейс остаётся доступен, а Gateway сообщает о недоступности вычислительного узла.

Пример потокового запроса:

~~~bash
curl -N https://llm.mikosmart.opik.net/v1/chat/completions \
  -H "Authorization: Bearer $LLM_CONTROL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "active",
    "messages": [{"role": "user", "content": "Ответь одним словом: OK"}],
    "stream": true
  }'
~~~

Поток должен завершаться маркером data: [DONE].

## 11. Обслуживание и обновление

### Просмотр состояния и журналов

~~~bash
cd /opt/llm-control/deploy
docker compose ps
docker compose logs --tail=100
docker compose logs -f backend
docker compose logs -f frontend
~~~

### Обновление серверной части

Сначала проверьте Git и создайте резервную копию. Затем:

~~~bash
cd /opt/llm-control
git status
git pull --ff-only
cd deploy
docker compose config
./deploy.sh
docker compose ps
~~~

Скрипт пересоберёт образы и запустит контейнеры. Именованный volume с базой данных сохраняется.

Для обновления Agent на Windows остановите задачу Agent, обновите файлы репозитория и зависимости. Не удаляйте agent/.env: в нём находятся секрет и локальные настройки. После обновления запустите Agent и проверьте подключение.

### Остановка и запуск

~~~bash
cd /opt/llm-control/deploy
docker compose stop
docker compose start
~~~

Удаление контейнеров без удаления данных:

~~~bash
docker compose down
~~~

Не используйте docker compose down -v, если не собираетесь намеренно удалить базу и данные приложения.

## 12. Резервное копирование

Критически важные данные:

- SQLite: /data/llm-control.db внутри Backend-контейнера;
- серверные секреты: deploy/.env;
- конфигурация Windows Agent: agent/.env.

Создайте защищённый каталог:

~~~bash
cd /opt/llm-control/deploy
mkdir -p backups
chmod 700 backups
~~~

Для согласованной резервной копии SQLite используйте встроенный механизм SQLite Backup API:

~~~bash
docker exec llm-control-backend python -c "import sqlite3; s=sqlite3.connect('/data/llm-control.db'); d=sqlite3.connect('/data/llm-control.db.backup'); s.backup(d); d.close(); s.close()"
docker cp llm-control-backend:/data/llm-control.db.backup "./backups/llm-control-$(date +%F).db"
docker exec llm-control-backend rm -f /data/llm-control.db.backup
cp .env "./backups/deploy-$(date +%F).env"
chmod 600 backups/*
~~~

Скопируйте agent/.env с Windows-ПК в защищённое хранилище отдельно. Не храните резервные копии секретов в публичном Git-репозитории.

Восстанавливайте базу только при остановленном Backend. Сначала сохраните текущую базу, затем восстановите файл резервной копии по пути /data/llm-control.db, выставьте владельца 10001:10001 и запустите Backend. После восстановления проверьте журналы и вход администратора.

## 13. Удаление

На сервере:

~~~bash
cd /opt/llm-control/deploy
docker compose down
~~~

Эта команда сохраняет том с данными. Для полного удаления приложения вместе с базой данных потребуется отдельно удалить Docker volume. Перед этим сохраните резервную копию и проверьте фактическое имя тома:

~~~bash
docker volume ls
~~~

На Windows-ПК:

~~~powershell
cd C:\LLM-Control\agent
.\uninstall-agent.ps1
~~~

Удаление Agent не удаляет Ollama и скачанные модели. Их удаление выполняется отдельно средствами Ollama.

## 14. Диагностика

| Симптом | Что проверить |
|---|---|
| Домен не открывается | DNS A/AAAA, NAT, TCP 80/443, UFW |
| Ошибка TLS | Срок действия сертификата, пути сертификатов, nginx -t |
| Nginx возвращает 502 | docker compose ps, Backend :8000, Frontend :8085, журналы |
| Backend не запускается | ADMIN_PASSWORD и AGENT_TOKEN; минимальная длина и отсутствие шаблонных значений |
| Agent не подключается | URL сервера, TLS, совпадение AGENT_TOKEN и LLM_AGENT_TOKEN, node_id |
| Agent ONLINE, но Ollama недоступна | Запущена ли Ollama, отвечает ли 127.0.0.1:11434/api/version |
| Модели не отображаются | ollama list, состояние Agent, синхронизация |
| Gateway возвращает 401 | Пользовательский API-токен и Authorization: Bearer |
| Gateway возвращает 409 | Модель не активна или активная модель не выбрана |
| Gateway возвращает 503 | Windows-ПК выключен, Agent не подключён или Ollama недоступна |
| Wake-on-LAN не работает | BIOS/UEFI, настройки NIC, MAC, broadcast-адрес, поддержка WoL маршрутизатором |
| После Wake-on-LAN узел остаётся OFFLINE | Текущая задача Agent запускается при входе пользователя в Windows |

Полезные команды на MikoServer:

~~~bash
sudo nginx -t
sudo journalctl -u nginx -n 100 --no-pager
cd /opt/llm-control/deploy
docker compose ps
docker compose logs --tail=200 backend
docker compose logs --tail=200 frontend
curl -fsS http://127.0.0.1:8000/health
~~~

Дополнительная документация:

- [Архитектура](../docs/architecture.md)
- [Протокол Windows Agent](../docs/agent-protocol.md)
- [Справочник API](../docs/api.md)
- [Установка Windows Agent](../docs/windows-agent.md)
- [Подключение OpenCode](../docs/opencode.md)
- [Модель безопасности](../docs/security.md)
- [Стратегия тестирования](../docs/testing.md)
- [Локальная разработка](../docs/development.md)
