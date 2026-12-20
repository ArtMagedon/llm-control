
# LLM Control

**LLM Control** — локальная панель управления моделями Ollama с OpenAI-совместимым API. Все компоненты приложения запускаются на одном Windows-ПК: Ollama работает нативно, а интерфейс и Backend — в одном Docker-контейнере.

## Архитектура

- **Windows + Ollama** — нативный inference runtime. Ollama использует GPU и системные ресурсы Windows напрямую; проброс GPU в Docker не нужен.
- **Docker Desktop** — запускает единый контейнер LLM Control. Внутри находятся FastAPI, API Gateway и собранный React-интерфейс.
- **SQLite + Docker volume** — настройки панели, API-токены, диалоги и временные файлы загрузок.
- **LAN** — панель публикуется на порту 8081, чтобы к ней могли обращаться браузер и OpenCode на другом устройстве локальной сети. Ollama API не публикуется через Compose.

~~~text
Браузер / OpenCode в домашней сети
              |
              | HTTP :8081
              v
      Docker Desktop (Windows)
      +--------------------------+
      | LLM Control container   |
      | React static + FastAPI  |
      | SQLite / OpenAI Gateway |
      +--------------------------+
              |
              | http://host.docker.internal:11434
              v
       Ollama в Windows
              |
              v
         CPU / NVIDIA GPU
~~~

## Быстрый запуск

Требуются Windows 10/11, Docker Desktop с Linux containers / WSL 2 и установленная нативная версия Ollama.

1. Установите Ollama для Windows: [ollama.com/download](https://ollama.com/download).
2. Склонируйте репозиторий и перейдите в его каталог:

   ~~~powershell
   git clone https://github.com/ArtMagedon/llm-control.git
   cd llm-control
   ~~~

3. Настройте сетевой адрес Ollama для доступа из Docker:

   ~~~powershell
   .\scripts\setup-ollama.ps1
   ~~~

   Полностью завершите Ollama через значок в системном трее и запустите её снова из меню Пуск. Подробности и меры безопасности: [docs/windows-local-setup.md](docs/windows-local-setup.md).

4. Запустите панель:

   ~~~powershell
   .\scripts\start.ps1
   ~~~

   При первом запуске скрипт создаёт .env и генерирует случайный пароль администратора. Пароль выводится в PowerShell один раз — сохраните его. Затем Docker собирает образ и запускает контейнер.

5. Откройте http://localhost:8081. Для устройств в локальной сети используйте LAN-адрес Windows-ПК, который напечатает скрипт.

По умолчанию порт 8081 доступен на сетевых интерфейсах ПК. Ограничьте входящие подключения к нему профилем Private и своей локальной сетью в Windows Defender Firewall. Не настраивайте проброс портов 8081 или 11434 на маршрутизаторе и не публикуйте сервисы в Интернет.

## Основные возможности

- Вход администратора, смена пароля и управление API-токенами.
- Просмотр установленных и загруженных моделей Ollama.
- Загрузка модели из библиотеки Ollama по имени, импорт GGUF из Hugging Face или по прямой HTTP/HTTPS-ссылке, загрузка GGUF через браузер.
- Активация, выгрузка и удаление моделей.
- Настройки генерации и параметров модели.
- Playground с потоковой генерацией и сохранением истории диалога.
- OpenAI-совместимый API Gateway для OpenCode и других клиентов.

Проект рассчитан на один локальный экземпляр Ollama и одну активную модель. Удалённый Compute Agent, WebSocket-транспорт и Wake-on-LAN больше не используются. Для сохранения публичного домена на отдельном Linux-сервере предусмотрен самостоятельный необязательный модуль [Nginx → Windows](modules/nginx-windows-proxy/README.md): он перенаправляет запросы сайта на Windows-ПК, где работают LLM Control и нативная Ollama.

## OpenAI-совместимый API

Базовый адрес для клиентов в локальной сети:

~~~text
http://<IP-АДРЕС-WINDOWS-ПК>:8081/v1
~~~

Создайте токен в панели: **API tokens → Create API token**. Полное значение отображается только при создании.

Поддерживаются:

- GET /v1/models — список доступных моделей (активная модель).
- GET /v1/models/{id} — сведения об активной модели.
- POST /v1/chat/completions — потоковый и обычный Chat Completions, включая tool calls.
- POST /v1/completions — адаптер текстового Completion API.

Инструкция по подключению: [docs/opencode.md](docs/opencode.md). При использовании серверного Nginx-модуля вместо LAN-адреса Windows можно указывать публичный HTTPS endpoint.

## Управление

Из корня репозитория в PowerShell:

~~~powershell
.\scripts\start.ps1    # собрать образ и запустить
.\scripts\stop.ps1     # остановить контейнер, сохранив данные
.\scripts\update.ps1   # получить изменения Git и пересобрать
docker compose logs -f  # смотреть журнал
docker compose ps       # состояние контейнера
~~~

Данные хранятся в Docker volume llm_control_data. Обычная команда остановки не удаляет этот том. Команда docker compose down -v удаляет и контейнер, и данные — не используйте её без необходимости.

## Документация

- [Настройка Ollama и Windows](docs/windows-local-setup.md)
- [Архитектура](docs/architecture.md)
- [Разработка](docs/development.md)
- [OpenCode](docs/opencode.md)
- [Справочник API](docs/api.md)
- [Безопасность](docs/security.md)
- [Тестирование](docs/testing.md)
- [Модуль Nginx → Windows](modules/nginx-windows-proxy/README.md)
