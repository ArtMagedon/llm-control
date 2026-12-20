
# Настройка Windows и Ollama

## Требования

- Windows 10 или Windows 11.
- Нативная установка Ollama для Windows: [ollama.com/download](https://ollama.com/download).
- Docker Desktop с Linux containers и backend на WSL 2.
- PowerShell 5.1 или PowerShell 7.
- Доступ контейнера к сети Docker Desktop и возможность обращаться к Windows host.

Ollama остаётся обычным Windows-приложением. Её не нужно помещать в Docker или настраивать NVIDIA GPU passthrough.

## 1. Установка и проверка Ollama

Установите Ollama, запустите приложение и проверьте локальный API:

~~~powershell
Invoke-RestMethod http://127.0.0.1:11434/api/version
ollama list
~~~

Если моделей ещё нет, загрузите одну из Ollama CLI:

~~~powershell
ollama pull qwen3:8b
~~~

Название модели здесь приведено как пример; выберите модель, соответствующую объёму VRAM и оперативной памяти ПК.

## 2. Разрешить подключение контейнера

Ollama по умолчанию слушает 127.0.0.1:11434. Docker Desktop обращается к службе на Windows-хосте через специальное имя host.docker.internal. Для этого Ollama должна принимать соединения не только на loopback.

Из корня репозитория выполните:

~~~powershell
.\scripts\setup-ollama.ps1
~~~

Скрипт устанавливает пользовательскую переменную окружения Windows:

~~~text
OLLAMA_HOST=0.0.0.0:11434
~~~

Затем полностью завершите Ollama через значок в системном трее и запустите её снова из меню Пуск. Ollama наследует пользовательские и системные переменные окружения при запуске.

Проверьте, что процесс по-прежнему отвечает:

~~~powershell
Invoke-RestMethod http://127.0.0.1:11434/api/version
~~~

**Безопасность:** 0.0.0.0 заставляет Ollama слушать все сетевые интерфейсы. Сам API Ollama не защищён API-токенами LLM Control. Не публикуйте порт 11434 на маршрутизаторе и не создавайте правило Firewall, открывающее его для всей сети без необходимости. Если Docker не может подключиться, проверьте правила Windows Defender Firewall и политику сетевого доступа для Docker Desktop (com.docker.backend.exe). Оставьте порт 11434 недоступным для внешних сетей.

## 3. Docker Desktop и LLM Control

Запустите Docker Desktop, убедитесь, что активен Linux container engine, затем из корня репозитория выполните:

~~~powershell
.\scripts\start.ps1
~~~

Docker Compose собирает единый контейнер и публикует веб-приложение на TCP 8080. Контейнер обращается к Ollama по адресу:

~~~text
http://host.docker.internal:11434
~~~

Проверить состояние можно командами:

~~~powershell
docker compose ps
docker compose logs -f
~~~

Если на странице панели показано состояние Ollama OFFLINE, проверьте подключение из контейнера:

~~~powershell
docker compose exec llm-control python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/version', timeout=5).read().decode())"
~~~

При ошибке DNS или соединения проверьте состояние Docker Desktop, значение OLLAMA_HOST, перезапуск Ollama и блокировки Firewall.

## 4. Доступ из локальной сети

По умолчанию порт панели публикуется на всех интерфейсах Windows-ПК. В PowerShell скрипт запуска выводит IPv4-адреса ПК. С другого устройства можно открыть:

~~~text
http://<IP-АДРЕС-WINDOWS-ПК>:8080
~~~

В Windows Defender Firewall разрешайте TCP 8080 только в частном профиле и для доверенной локальной сети. Не перенаправляйте этот порт с Интернет-маршрутизатора. Для исключительно локального доступа на ПК измените публикацию в docker-compose.yml на 127.0.0.1:8080:8000.

## 5. Где находятся модели и данные

Ollama хранит скачанные модели в собственном каталоге Windows пользователя (по умолчанию %USERPROFILE%\.ollama\models). LLM Control не копирует веса в Docker.

Пользователи, настройки, токены, история диалогов и временные импорты находятся в Docker volume llm_control_data. Обычная остановка контейнера не удаляет его. Для полного удаления данных используется docker compose down -v; команда необратимо удаляет БД панели и временные файлы.

## 6. Переменные окружения

| Переменная | Назначение |
|---|---|
| ADMIN_USERNAME | Логин администратора, по умолчанию admin |
| ADMIN_PASSWORD | Пароль администратора; минимум 14 символов |
| OLLAMA_BASE_URL | Адрес Ollama из контейнера; обычно http://host.docker.internal:11434 |
| OLLAMA_TIMEOUT_SECONDS | Тайм-аут коротких запросов к Ollama |
| GENERATION_TIMEOUT_SECONDS | Тайм-аут длительных операций генерации и импорта |
| MAX_UPLOAD_BYTES | Максимальный размер загружаемого GGUF-файла |
| DEFAULT_CONTEXT_SIZE | Контекст по умолчанию для новых моделей |
| COOKIE_SECURE | Атрибут Secure для cookie; false в локальном HTTP-режиме |

Файл .env автоматически создаётся скриптом первого запуска. Не отправляйте его в Git и не передавайте пароль администратора или API-токены третьим лицам.
